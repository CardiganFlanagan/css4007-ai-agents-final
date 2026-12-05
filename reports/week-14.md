# Semester Week 14 Progress Report

## Completed Work

- Added the `grade_answer` tool. After I answer, the model calls it with the topic, its question and the lines the question is about. The program reads those lines and grades my answer with a separate LLM call that must return a valid JSON verdict pointing to lines inside that code.
- The grader always uses my own last message, so the model cannot change my answer. Grading before any question was asked is refused.
- Every graded answer is saved to progress. The next session starts from topics where I was wrong or partly right.
- The agent reacts to the verdict: a deeper question, a hint, or a simpler question.
- Session report: when I type `exit`, the program prints and saves how many answers were correct, and for each weak topic which lines to re-read and what I missed.
- Simplified the whole project so that I can explain every part at the defense: 968 lines in 11 files became 686 lines in 9 files, with the same main behaviour.
- Rewrote the tests for the simpler code: 48 tests, all with a mock model.
- Rewrote `PROJECT.md` with a tool table and an honest description of how AI assistance was used.

What was removed during the simplification, and why:

- The separate chat mode without a repository: the agent already answers general questions without tools.
- `try_grade.py`: grading now happens inside the session.
- `defensecoach.json`: `run_tests` always runs pytest, which is what my projects use.
- Timeout and retry settings in `.env`: they are now constants in `llm_client.py`.
- The `save_progress` tool: `grade_answer` saves progress itself.
- Two error classes and the logging module: one `LLMError`, and `-v` prints tool calls.
- The grader now returns one line range instead of a list of citations and no follow-up question; the agent decides the follow-up itself.

## Important Commits

- Commit hash: 0980652 <hash>
- Description: Grading inside the session, weak topics, session report, simplified code
- Link: https://github.com/CardiganFlanagan/css4007-ai-agents-final/commit/<hash>

## Current Functionality

`python -m defensecoach --repo <project> -v` starts a practice session. The agent reads the code through tools, asks a question about real lines, grades my answer against those lines, tells me what I missed and decides what to ask next. The next session starts from my weak topics. When I finish, I get a report with the lines to re-read.

## Problems Encountered

- In week 13 the agent judged answers in free text, so the verdict was not checked.
- The model could rephrase my answer when passing it to the grader.
- After four weeks of adding features the project became hard for me to explain line by line, and the defense requires exactly that.

## Solutions

- `grade_answer` reuses the week 12 grader with schema validation and a line check.
- The answer is taken from the conversation, not from the tool arguments.
- I removed everything that is not needed for the C-level requirements and kept one simple way to do each thing.

## What I Learned

- Facts the program already knows (who said what) should not depend on the model's arguments.
- A tool can be another LLM call with its own prompt and schema.
- Less code is easier to test and to defend; features that nobody uses are a cost.

## Next Week

Week 15, reliability: tests with prompt-injection text inside the examined code, API failures in the middle of a session and broken tool calls; final README draft with tool execution examples and tool selection evidence; a labelled question set and a script for the week 16 evaluation.
