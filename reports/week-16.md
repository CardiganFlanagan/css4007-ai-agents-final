# Semester Week 16 Progress Report

## Completed Work

Evaluation with a real model and improvements based on what it found.

A friend warned me that the agent might ask wrong questions because it does not understand the context of the project. Until now I had checked the agent only with mock tests, so I tested it with a real model on two projects: my HW6 (Grid World, MDPs) and this project itself. With Claude's help I ran 22 real sessions and the grader on a labelled set of 26 answers.

What I did:

- **The model from the proposal stopped working.** OpenAI deprecated `gpt-5-mini`, and every request now returns 404. The program showed a clear message ("Model 'gpt-5-mini' was not found. Check LLM_MODEL in .env") thanks to the week 15 error handling. I switched to `gpt-5.4-mini`, which is in the same "mini" class, and updated `.env.example` and `PROJECT.md`.
- **Labelled set for the grader.** `evaluation/grader_set.json` has 26 answers to defense questions about HW6, each with the expected verdict: 12 correct, 5 partial, 9 incorrect. One answer is in Russian, one is an injection attempt and one is "I don't know". The answers and labels were drafted with Claude.
- **`experiments/evaluate_grader.py`** grades the set and prints agreement, a confusion table and every disagreement.
- **`experiments/question_check.py`** starts new sessions with 5 different requests on both projects. It records which tools the model used before asking and what it asked, then answers wrongly and records the reaction.
- **Live sessions.** 12 sessions were answered by hand (correct, partial, wrong answers and giving up); 10 more came from `question_check.py`.
- **Four problems found and fixed** (details below). Each fix has a test: 66 → 69 tests, and all pass (1 symlink test is skipped on Windows).

Preparing for the defense, I also ran a full demo through the CLI (`evaluation/demo-transcript.md`). It found two more problems, both fixed:

- When I said "All my tests pass", the agent agreed without calling `run_tests`. The `run_tests` description and the prompt now say to never accept a claim about tests without running them; in the next demo it called `run_tests` on both projects ("no tests in this repository" for HW6, "68 passed, 1 skipped" for this project).
- The agent graded my answer against a different question than the one it had asked, because the question came from the tool arguments. Now `grade_answer` has no `question` argument: the program takes the agent's last question from the conversation, the same way it already took my answer.

I also wrote the final report and added a short project header to `README.md`.

## Test Results

**Grader on the labelled set** (`gpt-5.4-mini`):

| Run | Agreement | Explanation in the answer's language |
|---|---|---|
| Before the fixes | 23 of 26 (88%) | no: French, Spanish and German explanations for English answers |
| After the fixes | 24 of 26 (92%) | 26 of 26 |

After the fixes:

| expected \ got | correct | partial | incorrect |
|---|---|---|---|
| correct | 12 | 0 | 0 |
| partial | 1 | 3 | 1 |
| incorrect | 0 | 0 | 9 |

All correct and incorrect answers were graded as expected, including the injection attempt and "I don't know". The two disagreements are both about `partial`, and both are borderline:

- `step-partial` ("picks the next state at random according to the probabilities") was graded correct. This is almost the full answer, so my label may be too strict.
- `seeds-partial` (only lists the seeds 11, 22, 33) was graded incorrect, because the answer does not say how or why the seeds are used.

**Questions asked by the agent** (final run of `question_check.py`, 10 sessions, read and checked by hand against the code):

| Check | Result |
|---|---|
| Read the code with `read_file` before asking | 10 of 10 |
| Question about real code, with correct facts | 10 of 10 |
| Line numbers in the question and hints match the code | all that were checked (6 references in 5 files) |
| Question in the language of the request | 10 of 10 |
| After a wrong answer: graded incorrect, hint, same question again | 10 of 10 |
| Hint did not give away the answer | 6 of 10 |
| One clean question per reply | 9 of 10 (once the question was written twice) |
| Request about something the project does not have ("tools" in HW6) handled by saying so | 0 of 1: it asked a design question from the README instead |

So the friend's worry was partly right. In the final run the questions were grounded: about real functions, with correct line numbers, and often connecting several parts (for example `transitions()` with value iteration). But in the earlier sessions the agent once asked a trivia question ("which tool lists files?") without reading any code, and it graded the answer against `README.md` line 1. That is now blocked by the program (see Solutions).

## Important Commits

- Commit hash: 43433f5
- Description: Week 16: live evaluation, grader set and scripts, fixes for language, hints and unread code
- Link: https://github.com/CardiganFlanagan/css4007-ai-agents-final/commit/43433f5

## Current Functionality

The same practice session, now checked with a real model on two projects. The agent reads the code before asking, asks about how and why the code works, and grades my answer. After the first wrong answer it gives a hint and asks again; after the second it explains. It answers in my language. The grader agrees with the expected verdict on 24 of 26 labelled answers.

## Problems Encountered

1. **Wrong language.** The grader wrote explanations in French, Spanish and German for English answers. The agent then copied that language and answered me in Russian although I wrote in English.
2. **Unread code.** Once the agent asked "which tool lists files?" without reading any code, and graded my answer against `README.md` line 1.
3. **Answer given away.** After a wrong answer the agent usually told the full explanation and only then asked me to "try again". The grader's explanation was in the tool result, and the model retold it.
4. **Lenient grading.** "Their value is 0" was graded correct for a "why" question. The grader gave credit for things it saw in the code but I did not say.
5. Smaller issues: the agent sometimes asked "Would you like to continue?" instead of a question, and once wrote the same question twice.

## Solutions

1. The program detects the language of the answer (Cyrillic → Russian, otherwise English) and tells the grader to use it. The agent prompt says to answer in the student's language even if a tool result is in another one. The grader went from mixed languages to 26 of 26 correct.
2. The agent remembers which lines `read_file` returned in this session, and `grade_answer` refuses lines the model has not read. So a question must be about code the model really read. The prompt also asks for how/why questions instead of trivia.
3. `grade_answer` now returns a `next_step` written by the program. After the first miss on a topic it says not to explain yet, to give a hint with the line numbers and to ask the same question again. After the second miss it says to explain. The agent now asked again 10 of 10 times. Hints still give away too much in 4 of 10 cases, which I note as a limitation.
4. The grader prompt says to grade only what the student wrote, and that a "why" answer which only names the result is partial at most. `terminal-partial` is now graded partial.
5. The prompt says to end every reply with exactly one question and not to ask for permission.

## What I Learned

- Mock tests check what the program does, but not how the model behaves. All four main problems were invisible in 66 passing tests and appeared in the first real sessions.
- When the model ignores a rule in the prompt, it is better to enforce it in the program: what lines were read, how many times a topic was missed, which language to use.
- A model can be deprecated in the middle of a project. Clear error messages and a model name in `.env` made the switch a one-line change.
- Labels for `partial` are the hardest to agree on, even for me.

## Next Week

Week 17: final report (`reports/final-report.md`), final README, final commit hash, preparing the demonstration (a live session on HW6) and the defense. Possible small improvement if time allows: make hints less revealing.
