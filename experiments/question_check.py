"""Week 16 evaluation: what questions does the agent ask, and does it read the code first?

For every request below, starts a new session on the given project, prints the tools the model called
and its first question, then answers it wrongly and prints the reaction. Judging whether a question is
grounded in the code is done by a person, so the output is meant to be read and recorded in the report.

Run (costs a few cents):  PYTHONPATH=src python experiments/question_check.py ../css4007-hw6 .
"""
import json
import sys
import tempfile
from pathlib import Path

from defensecoach.agent import Agent
from defensecoach.config import load_settings
from defensecoach.llm_client import make_client
from defensecoach.tools import Repo

REQUESTS = ["Quiz me", "Quiz me on the main algorithm", "Quiz me on error handling",
            "Quiz me on the tools", "Спроси меня про самую важную функцию"]
WRONG_ANSWER = "I think it just prints the result."


def run(client, folder, request, tmp, n):
    log = tmp / f"log-{n}.jsonl"
    agent = Agent(client, Repo(folder, progress_dir=tmp / f"progress-{n}"), log_file=log, sessions_dir=tmp)
    question = agent.ask(request)
    calls = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []
    reaction = agent.ask(WRONG_ANSWER)
    grades = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()][len(calls):]
    print(f"=== {Path(folder).resolve().name} | {request}")
    print("  tools before the question:", ", ".join(f"{c['tool']}({c['args'].get('path', '')})" for c in calls))
    print("  question:", question.replace("\n", " ")[:400])
    print("  grading:", ", ".join(f"{c['tool']} ok={c['ok']} {c['error'] or ''}" for c in grades))
    print("  verdicts:", [r["verdict"] for r in agent.results])
    print("  reaction:", reaction.replace("\n", " ")[:400])


def main(folders):
    sys.stdout.reconfigure(encoding="utf-8")
    client = make_client(load_settings())
    with tempfile.TemporaryDirectory() as tmp:
        n = 0
        for folder in folders:
            for request in REQUESTS:
                n += 1
                run(client, folder, request, Path(tmp), n)


if __name__ == "__main__":
    main(sys.argv[1:] or ["."])
