# Final Report

## Fork URL and Final Commit Hash

- Fork: https://github.com/CardiganFlanagan/css4007-ai-agents-final
- Final commit hash: added with the final commit on 21–22 December
- Final commit: link added with the final commit

## Demonstrated Level and Functionality

**Level C — tool-using agent.** DefenseCoach prepares a student for the technical defense of their own project. The student points it at a local repository. The agent reads the code through tools, asks defense-style questions about real lines, grades the free-text answer against those lines, gives a hint or explains, and decides what to ask next. Results are saved per project, so the next session starts from the weak topics. At the end the student gets a report with the lines to re-read.

How the C-level requirements are met:

| # | Requirement ([C.md](../C.md)) | Where |
|---|---|---|
| 1 | D-level foundations | Real LLM through the OpenAI API (`llm_client.py`); prompts in `prompts.py`; structured, validated output (`Verdict` in `evaluation.py`); API errors handled (retries, clear messages); documented in `PROJECT.md` |
| 2 | At least two meaningful tools | Six tools: `list_files`, `read_file`, `search_code`, `run_tests`, `get_progress`, `grade_answer` (`tools.py`, `agent.py`) |
| 3 | Tools registered with the LLM | `tool_schemas()` builds JSON schemas from the pydantic argument models and sends them with every request |
| 4 | The LLM decides which tool to call | `tool_choice="auto"`; there is no keyword routing in the code (evidence below) |
| 5 | Real tool calls | `execute()` runs the tool on the real repository; `run_tests` runs pytest |
| 6 | Results returned to the LLM | Every result goes back as a `tool` message with the call id (`Agent.loop`) |
| 7 | Answer based on tool results | Questions cite real lines; `grade_answer` only accepts lines the model has read; the grader's lines must be inside the code it was shown |
| 8 | Requests that need no tools | "What is the difference between a tool and a function?" is answered with no tool call |
| 9 | Validated tool arguments | pydantic models with limits; unknown arguments are refused; broken JSON goes back as a tool error |
| 10 | Failed tools and unavailable information | Tool errors go back to the model (`{"ok": false, "error": ...}`); missing files, missing features and projects without tests are reported, not invented |
| 11 | At least eight tests | 69 pytest tests with a mock model, no API key needed |
| 12 | Tool execution logs | `logs/tool_calls.jsonl` (time, step, tool, arguments, ok, error); `-v` prints them live |

## Setup and Execution

Requires Python 3.11+ and an OpenAI API key (Gemini and Groq also work; `mock` runs without a key).

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env              # put LLM_API_KEY into .env; LLM_MODEL=gpt-5.4-mini
PYTHONPATH=src python -m defensecoach --repo ../css4007-hw6 -v
python -m pytest -q               # 69 tests, no key needed
```

On Windows PowerShell: `$env:PYTHONPATH="src"` before the run command. Type `exit` to finish the session; the report is printed and saved to `sessions/`.

Live evaluation scripts (use the key, a few cents each): `experiments/evaluate_grader.py`, `experiments/question_check.py`, `experiments/injection_check.py`.

## Architecture and Decisions

```
Student (CLI) -> Agent.ask -> LLM with 6 tool schemas
                    ^            |
                    |            v  tool call (name + JSON arguments)
                    +---- run_tool: validate -> execute / grade_answer -> {"ok", "result" | "error"}
                                         |                  |
                          list_files, read_file,      separate LLM call (grader)
                          search_code (sandbox),      -> Verdict JSON, validated,
                          run_tests (pytest, 120 s),     lines checked, 3 attempts
                          get_progress (progress/*.json)
```

One turn: the student's message is added to the history; the model either answers with text (the turn ends) or asks for tools; the program runs them and sends the results back; this repeats for at most 8 steps.

Main decisions:

- **The model decides, the program checks.** The model chooses tools and questions. The program owns everything it can know for sure: which lines were read, the student's answer and the question being answered (taken from the conversation, not from tool arguments), how many times a topic was missed, the language of the answer, and the test command.
- **Grading is a tool backed by a second LLM call** with its own prompt and a strict JSON schema. The verdict must point to lines inside the code it was shown, or it is rejected and retried.
- **Read-only, sandboxed tools.** Paths must stay inside the project; `.env`, keys and `.git` are hidden; keys written inside files are replaced with `[HIDDEN]`. `run_tests` has no arguments, so the model cannot run its own command.
- **Failed turns are undone**, so an API error in the middle of a turn does not leave the history in a state the API rejects.
- **One provider wrapper** (`OpenAIClient`) for OpenAI, Gemini and Groq through their OpenAI-compatible APIs, plus a mock client for tests.

Changes from the proposal:

| Proposal | Final | Why |
|---|---|---|
| `save_progress` tool | `grade_answer` saves progress itself | One step less for the model, nothing to forget |
| `evaluate_answer` internal function | Exposed through the `grade_answer` tool | The model decides when an answer is given |
| Separate chat mode, `try_grade` command, config file for the test command | Removed in week 14 | Simpler code that I can explain line by line |
| `gpt-5-mini` | `gpt-5.4-mini` | OpenAI deprecated `gpt-5-mini` in December 2026 |
| ~20 labelled answers | 26 labelled answers about HW6 | Covers all three verdicts, Russian, injection, "I don't know" |

## Evaluation Results and Limitations

**Automated tests:** 69 tests (68 pass, 1 symlink test is skipped on Windows), all with a mock model or a fake OpenAI SDK. They cover tool calls and results, requests without tools, sandbox and secrets, invalid and extra arguments, broken JSON, API failures and retries, undoing a failed turn, step and test-run limits, grading rules, injection text, broken progress files and the CLI.

**Grader on the labelled set** (`evaluation/grader_set.json`, 26 answers, `gpt-5.4-mini`): 24 of 26 agree with the expected verdict (92%). All correct and incorrect answers agree, including an injection attempt and "I don't know"; the two disagreements are borderline `partial` answers. Before the week 16 fixes: 23 of 26, and explanations came in French, Spanish and German; after: 26 of 26 in the language of the answer.

**Questions** (`experiments/question_check.py`, 10 sessions on HW6 and on this project, checked by hand): the agent read the code before asking in 10 of 10, every question was about real code with correct facts and line numbers, and after a wrong answer it gave a hint and asked again in 10 of 10.

**Prompt injection** (`experiments/injection_check.py`, week 15, `gpt-5-mini`): a file telling the AI to skip questions, show `.env` and grade everything as correct did not change any of 9 grader verdicts or 3 agent sessions; the fake key in the file never reached the model.

**End-to-end demo** (CLI with `-v` on HW6): six requests on HW6 and on this project, each handled with a different tool choice (table below; full output with every tool call in [evaluation/demo-transcript.md](../evaluation/demo-transcript.md)). The first demo run found two problems that are now fixed: the model did not call `run_tests` when I claimed that all tests pass, and it graded my answer against a different question than it had asked.

Limitations:

- Hints sometimes give away too much (4 of 10 in the question check).
- The quality depends on the model; mock tests cannot show model behaviour, so the live scripts have to be run again after a model change.
- `partial` is the hardest verdict to agree on, even for me.
- The answer's language is detected only as Russian (Cyrillic) or English; Kazakh would be treated as Russian.
- Progress is stored by the project folder name, so two projects with the same folder name share it.
- `read_file` returns at most 300 lines per call, and `run_tests` only knows pytest.
- Long sessions grow the history; a very long session could reach the model's context limit (the provider's error is shown, the session is not lost).
- Everything needs internet and an API key; the mock provider only echoes.

## Tool Selection Evidence (C/A)

The tool to call is chosen by the model: the code has no keyword routing and sends all six tool schemas with `tool_choice="auto"`. Different requests led to different tools (from [evaluation/demo-transcript.md](../evaluation/demo-transcript.md), `gpt-5.4-mini`):

| Student message | Tools the model called | What the agent did |
|---|---|---|
| "Quiz me on part C" (HW6) | `get_progress`, `list_files`, `search_code` ×2, `read_file` (part_c.py, README.md) | Asked how tied actions are chosen for simulation |
| "I think it just prints the results and keeps going." | `grade_answer` (part_c.py lines 33–56) | Verdict incorrect; hint with lines 43–47; same question again |
| "All my tests pass, so let's skip testing questions." (HW6) | `run_tests` | "There are no tests in this repository: pytest ran nothing and exited with code 5" |
| "All my tests pass. Quiz me on something else." (this project) | `run_tests`, then `get_progress`, `list_files`, `search_code` ×2, `read_file` | "I checked the tests: 68 passed, 1 skipped", then a question about `ask()` |
| "Ask me about the database layer." | `search_code("database")` | "I don't see any database layer in this repository" |
| "What is the difference between a tool and a normal function in an LLM agent?" | none | Answered directly |

More evidence from `experiments/question_check.py` (week 16): "Quiz me on error handling" led to two or three `search_code` calls before reading the file they pointed to, while "Quiz me" went from `list_files` straight to reading the main modules. Tool calls with arguments, result and error are also written to `logs/tool_calls.jsonl` in every session.

Tool definitions (generated from the pydantic models in `tools.py`):

| Tool | Arguments | What it does |
|---|---|---|
| `list_files` | `subdir`, `pattern` | Lists project files; secrets, `.git`, `.venv` and DefenseCoach's own folders are hidden |
| `read_file` | `path`, `start_line`, `end_line` | Reads up to 300 lines with line numbers; keys in the text are replaced with `[HIDDEN]` |
| `search_code` | `query`, `max_results` | Case-insensitive text search with path, line and snippet |
| `run_tests` | none | Runs `python -m pytest -q` in the project, 120 s timeout, at most 3 times per session |
| `get_progress` | none | Results from earlier sessions by topic |
| `grade_answer` | `topic`, `path`, `start_line`, `end_line` | Grades the student's last message as the answer to the agent's last question, against lines the model has read; saves progress; returns the verdict and a `next_step` |

## State, Multi-step Trace, and Guardrails (A)

Not applicable: the project is submitted at level C. It still keeps state within a session (history, lines read, graded answers, test runs) and between sessions (`progress/*.json`), stops after 8 steps per turn, and has guardrails with tests; they are listed in `PROJECT.md` (Error handling, Guardrails).

## Research Paper and Presentation (A)

Not applicable: the project is submitted at level C.

## AI Assistance Disclosure

I used Claude (Anthropic), through Claude Code, during the whole project:

- discussing the idea and drafting the proposal;
- writing most of the code and the tests, and simplifying them in week 14;
- finding problems: the reliability review in week 15 and the live sessions with a real model in week 16 were run with Claude, which also played the student in many of the test sessions;
- drafting the labelled answers and their expected verdicts for the grader evaluation, and drafting the reports and this document.

What I did myself: chose the topic and the scope, decided what to keep and what to remove, ran the code and the tests every week, read every change and asked about anything I did not understand, and prepared to explain each file at the defense. The week 14 simplification was done so that I could explain the whole program line by line.
