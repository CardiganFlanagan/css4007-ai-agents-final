# DefenseCoach

An LLM agent that prepares a student for the technical defense of their own project.
It reads the student's repository through tools, asks defense-style questions about real code,
grades the answers against that code and decides what to ask next.
Proposal: [reports/proposal.md](reports/proposal.md).

**Status (week 14):** complete practice session with grading, progress between sessions and a session report.
The code was also simplified this week (fewer files and options, same behaviour).

## Setup

Requires Python 3.11+.

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then put your key into .env
```

Default provider is OpenAI (`LLM_PROVIDER=openai`, `LLM_MODEL=gpt-5-mini`). Alternatives: `gemini`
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

48 tests with a mock model and a fake OpenAI SDK, no API key needed.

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
| `agent.py` | Agent loop, `grade_answer`, input check, weak topics, tool log |
| `tools.py` | The tools, path sandbox, argument models, tool schemas, `execute()` |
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
| `grade_answer` | `topic`, `question`, `path`, `start_line`, `end_line` | Grades the student's last message against those lines with a separate LLM call, saves progress |

## Error handling

| Situation | Behaviour |
|---|---|
| No key, unknown provider, wrong `--repo` | Clear error, exit code 2 |
| Timeout (60 s), connection error, rate limit, 5xx | 3 attempts with 1 s and 2 s pauses, then "service is not responding" |
| Wrong API key or model | Not retried, clear message |
| Empty or too long message | Rejected before calling the model |
| Path outside the project, `..`, symlink out, `.env`, `.git` | Refused by the sandbox |
| Wrong tool arguments or unknown tool | Error sent back to the model, no crash |
| Missing, binary or huge file | Clear tool error |
| Tests hang | Timeout error |
| Model keeps calling tools | Stops after 8 steps |
| Grader returns broken JSON or lines it was not shown | Retried with the error explained, max 3 attempts |
| Model grades before asking, or passes its own version of the answer | Refused / ignored: the student's last message is always used |

## AI assistance

Claude (Anthropic) was used throughout the project: to discuss the idea, draft the proposal,
write and later simplify most of the code and tests, and prepare for the defense.
Every week I ran the code and the tests, read the changes and asked about anything I did not understand.
Details per week are in `reports/`.
