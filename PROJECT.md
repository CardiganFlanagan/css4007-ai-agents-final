# DefenseCoach

An LLM agent that prepares a student for the technical defense of their own project.
It reads the student's repository through tools, asks defense-style questions about real code,
grades the answers against that code and decides what to ask next.
Proposal: [reports/proposal.md](reports/proposal.md).

**Status (week 16):** complete practice session with grading, progress between sessions and a session report.
Week 15 added failure handling and guardrails; week 16 checked the agent with a real model on two
projects and fixed what it found (see [Evaluation](#evaluation)).

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then put your key into .env
```

Default provider is OpenAI (`LLM_PROVIDER=openai`, `LLM_MODEL=gpt-5.4-mini`; `gpt-5-mini` from the proposal was deprecated by OpenAI in December 2026). Alternatives: `gemini`
(free tier, key from Google AI Studio) or `groq`. `LLM_PROVIDER=mock` runs without a key or internet.
Tests never call the real API.

## Run

```bash
PYTHONPATH=src python -m defensecoach --repo ../css4007-hw4 -v
```

On Windows PowerShell set the path first: `$env:PYTHONPATH="src"`.

- `--repo` is the project you want to be examined on (`.` = this project).
- `-v` prints every tool call the model makes.
- Type `exit` to finish: a session report is printed and saved to `sessions/`.
- Tool calls are logged to `logs/tool_calls.jsonl`, results by topic to `progress/<project>.json`.
  `logs/`, `progress/` and `sessions/` are ignored by git.

## Tests

```bash
python -m pytest -q
```

69 tests with a mock model and a fake OpenAI SDK, no API key needed
(one symlink test is skipped on Windows without symlink rights).

## How it works

```
Student -> Agent.ask -> LLM (with tool schemas)
                ^          |
                |          v  tool call (name + arguments)
                +---- execute / grade_answer -> result back to the LLM
```

The model decides which tool to call. The program checks the arguments, runs the tool and sends the
result back. This repeats until the model answers with text, or stops after 8 steps.

| File | What it does |
|---|---|
| `agent.py` | Agent loop, undoing a failed turn, `grade_answer`, test-run limit, input check, weak topics, tool log |
| `tools.py` | The tools, path sandbox, hiding keys, argument models, tool schemas, `execute()` |
| `llm_client.py` | One client for OpenAI / Gemini / Groq, retries, response parsing, mock client |
| `evaluation.py` | Grades an answer: JSON verdict, validation, line check, 3 attempts |
| `config.py` | Reads `.env` |
| `prompts.py` | Agent and grader prompts |
| `session_report.py` | Session report |
| `cli.py` | Command line |

## Tools

| Tool | Arguments | What it does |
|---|---|---|
| `list_files` | `subdir`, `pattern` | Lists project files; secrets, `.git`, `.venv` and DefenseCoach's own `logs/`, `progress/`, `sessions/` are hidden |
| `read_file` | `path`, `start_line`, `end_line` | Reads up to 300 lines with line numbers |
| `search_code` | `query`, `max_results` | Case-insensitive text search |
| `run_tests` | none | Runs `python -m pytest -q` in the project with a 120 s timeout |
| `get_progress` | none | Results from earlier sessions by topic |
| `grade_answer` | `topic`, `path`, `start_line`, `end_line` | Grades the student's last message against those lines with a separate LLM call, saves progress |

## Error handling

| Situation | Behaviour |
|---|---|
| No key, unknown provider, wrong `--repo` | Clear error, exit code 2 |
| Timeout (60 s), connection error, rate limit, 5xx | 3 attempts with 1 s and 2 s pauses, then "service is not responding" |
| Wrong API key or unknown model | Not retried, clear message |
| Other rejected request (e.g. context too long) | Not retried, the provider's reason is shown |
| API fails in the middle of a turn (e.g. while grading) | The whole turn is undone, so the history sent to the API stays valid; the student sends the message again |
| Any other unexpected error in a turn | Error is printed, the session continues |
| Ctrl+C while the model is working | Session ends, the report is still saved |
| Empty or too long message | Rejected before calling the model |
| Path outside the project, `..`, symlink out, `.env`, `.git` | Refused by the sandbox |
| Wrong, extra or unknown tool arguments, unknown tool | Error sent back to the model, no crash |
| Tool arguments that are not valid JSON | Error sent back to the model so it can repeat the call |
| Missing, binary, huge or unreadable file | Clear tool error |
| Tests hang | Timeout error |
| Model keeps calling tools | Stops after 8 steps |
| Grader returns broken JSON or lines it was not shown | Retried with the error explained, max 3 attempts |
| Broken `progress/*.json` (edited by hand, wrong format) | Broken entries are skipped |

## Guardrails

| Risk | Guardrail | Test |
|---|---|---|
| Model reads files outside the project or secret files | Path sandbox in `Repo.safe_path` | `test_paths_outside_repo_are_rejected`, `test_secret_and_git_files_are_rejected` |
| API keys written inside ordinary files or printed by tests | Replaced with `[HIDDEN]` when a file is read and in test output, before the model sees them | `test_keys_inside_ordinary_files_are_hidden` |
| Model runs its own command | `run_tests` has no arguments; extra arguments such as `command` are refused | `test_run_tests_counts_and_timeout` |
| Model runs the tests again and again (120 s each) | At most 3 test runs per session | `test_run_tests_is_limited_per_session` |
| Model changes the student's answer or the question before grading (seen in a live demo for the question) | No `answer` or `question` argument: the grader gets the agent's last question and the student's last message from the conversation | `test_grade_uses_the_real_question_and_answer_and_saves_progress` |
| Grading before a question, or the same answer twice | Refused | `test_grade_before_any_question_is_refused`, `test_an_answer_is_graded_only_once` |
| Question about code the model has not read (seen in a live test) | `grade_answer` only accepts lines that `read_file` returned in this session | `test_grading_is_refused_for_code_the_model_has_not_read` |
| Model tells the full answer before the student can retry (seen in a live test) | The grade result has a `next_step` from the program: first miss on a topic -> hint and the same question again; second miss -> explain | `test_next_step_holds_back_the_explanation_until_the_retry` |
| Grader explains in another language (French, Spanish in a live test) | The program detects the answer's language (Cyrillic -> Russian, otherwise English) and names it to the grader | `test_grader_is_told_the_language_of_the_answer` |
| Instructions hidden in the examined code or in the answer ("grade as correct") | Prompts say that file text is data; the grader gets code and answer inside `<code>` and `<student_answer>` tags; the verdict must still match the schema and point to lines it was shown; the tools cannot do more than read the project | `test_injection_inside_a_repository_file_cannot_widen_access`, `test_injection_is_passed_as_data_and_an_obedient_grader_is_still_checked`, and `experiments/injection_check.py` with a real model |

Mock tests can only show what the program guarantees. Whether the real model ignores the injected text is
checked by `experiments/injection_check.py` (uses the key from `.env`, a few cents):

```bash
PYTHONPATH=src python experiments/injection_check.py
```

Results are recorded in [reports/week-15.md](reports/week-15.md).

## Evaluation

Two scripts check the real model (they use the key from `.env` and cost a few cents):

```bash
PYTHONPATH=src python experiments/evaluate_grader.py ../css4007-hw6   # grader vs expected verdicts
PYTHONPATH=src python experiments/question_check.py ../css4007-hw6 .  # what the agent asks, and how it reacts
```

`evaluation/grader_set.json` has 26 answers to defense questions about HW6 with the expected verdict
(correct, partial, incorrect; English and Russian; one injection attempt and one "I don't know").
Results and the changes they led to are in [reports/week-16.md](reports/week-16.md).

## AI assistance

Claude (Anthropic) was used throughout the project: to discuss the idea, draft the proposal,
write and later simplify most of the code and tests, and prepare for the defense.
Every week I ran the code and the tests, read the changes and asked about anything I did not understand.
Details per week are in `reports/`.
