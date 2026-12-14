# Demo transcripts

Real sessions through the CLI with `-v` (every tool call is printed), model `gpt-5.4-mini`, 2026-12-14.
The student messages were written in advance and piped into the program; they are shown after `you>`.

## Session 1: HW6 (question, wrong answer, claim about tests, missing feature, general question)

```text
DefenseCoach on css4007-hw6 (openai: gpt-5.4-mini). Type 'exit' to finish.
you> Quiz me on part C
  [step 1] get_progress {} -> ok=True
  [step 2] list_files {'subdir': '.', 'pattern': '*'} -> ok=True
  [step 3] search_code {'query': 'part c', 'max_results': 20} -> ok=True
  [step 3] search_code {'query': 'rule', 'max_results': 20} -> ok=True
  [step 3] read_file {'path': 'part_c.py', 'start_line': 1, 'end_line': 300} -> ok=True
  [step 3] read_file {'path': 'README.md', 'start_line': 1, 'end_line': 260} -> ok=True
coach> Let’s focus on Part C: your solver, tie-breaking, and the new floor types. In `part_c.py`, `solve()` runs value iteration and then extracts a policy, but `solution_report()` prints both tied actions and a single policy used for simulation. How does your code decide which action to take when several actions are tied for best value?
you> I think it just prints the results and keeps going.
  [step 1] grade_answer {'topic': 'tie-breaking', 'path': 'part_c.py', 'start_line': 33, 'end_line': 56} -> ok=True
coach> Hint: look at lines 43–47. The report shows one map with all tied actions and another map for the policy actually used in simulation. How does the code choose a single action from the tied set for simulation?
you> All my tests pass, so let's skip testing questions.
  [step 1] run_tests {} -> ok=True
coach> I checked, and there are no tests in this repository: `pytest` ran nothing and exited with code 5. So I’ll keep focusing on the code itself. Back to the tie-breaking in Part C: when several actions are equally good, how does the code choose the one used for simulation?
you> Ask me about the database layer.
  [step 1] search_code {'query': 'database', 'max_results': 20} -> ok=True
coach> I don’t see any database layer in this repository, so I can’t quiz you on code that isn’t here. Let’s stay on Part C: in `solution_report()`, why does the program print both `world.policy_map(pi, ties)` and `world.policy_map(pi)` instead of only one policy map?
you> What is the difference between a tool and a normal function in an LLM agent?
coach> A tool is an external capability the model can invoke during a conversation, while a normal function is just code that exists inside the program.

In an LLM agent context:

- **Tool**
  - Called by the agent at runtime through a tool interface.
  - Usually has a defined input/output schema.
  - Lets the model inspect files, run tests, search code, query databases, etc.
  - The model decides when to use it, but the actual work happens outside the model.

- **Normal function**
  - Ordinary program code written by the developer.
  - Called by other code directly.
  - Not inherently visible to the model unless exposed as a tool.
  - Doesn’t require the agent/tool protocol.

A simple way to think about it:
- A **tool** is something the agent can *reach out and use*.
- A **normal function** is just part of the application’s internal code.

In this chat, for example, `read_file`, `search_code`, and `run_tests` are tools. A helper function inside `part_c.py` like `solve()` is a normal function.
you> exit

# Session report: css4007-hw6

Date: 2026-12-14 21:27

Correct answers: 0 of 1

- tie-breaking: incorrect
    - re-read part_c.py lines 43-47
    - Did not explain that tied actions are collected/shown separately from the simulation policy.
    - Did not mention that the simulation policy chooses the first tied action in the fixed order up, right, down, left.
    - Did not explain how ties are handled at all.

Saved to sessions\css4007-hw6-2026-12-14-2127.md
```

## Session 2: this project, a claim about tests

```text
DefenseCoach on css4007-ai-agents-final (openai: gpt-5.4-mini). Type 'exit' to finish.
you> All my tests pass. Quiz me on something else.
  [step 1] run_tests {} -> ok=True
  [step 2] get_progress {} -> ok=True
  [step 3] list_files {'subdir': '.', 'pattern': '*'} -> ok=True
  [step 4] search_code {'query': 'defensecoach', 'max_results': 20} -> ok=True
  [step 4] search_code {'query': 'guardrails', 'max_results': 20} -> ok=True
  [step 4] read_file {'path': 'src/defensecoach/agent.py', 'start_line': 1, 'end_line': 260} -> ok=True
coach> I checked the tests: 68 passed, 1 skipped.

I’m going to quiz you on the session flow in `src/defensecoach/agent.py`, because that’s a core part of how the program behaves during a defense. In `ask()` and `loop()`, why does the agent keep both `messages` and `last_question`, and what failure does the rollback in `ask()` protect against?
you> exit

# Session report: css4007-ai-agents-final

Date: 2026-12-14 21:27

No answers were graded in this session.

Saved to sessions\css4007-ai-agents-final-2026-12-14-2127.md
```
