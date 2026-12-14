"""Week 16 evaluation: how often does the grader agree with the expected verdict?

Reads evaluation/grader_set.json (answers about HW6 with the expected verdict), grades every answer
with the model from .env and prints agreement, a confusion table and every disagreement.

Run (costs a few cents):  PYTHONPATH=src python experiments/evaluate_grader.py ../css4007-hw6
"""
import json
import sys
from collections import Counter
from pathlib import Path

from defensecoach.config import load_settings
from defensecoach.evaluation import EvaluationError, evaluate_answer
from defensecoach.llm_client import LLMError, make_client
from defensecoach.tools import VERDICTS, Repo, read_file

SET_FILE = Path(__file__).parent.parent / "evaluation" / "grader_set.json"


def main(repo_folder):
    sys.stdout.reconfigure(encoding="utf-8")
    settings = load_settings()
    client = make_client(settings)
    repo = Repo(repo_folder)
    items = json.loads(SET_FILE.read_text(encoding="utf-8"))["items"]

    pairs, misses = Counter(), []
    for item in items:
        piece = read_file(repo, item["path"], item["start_line"], item["end_line"])
        try:
            verdict = evaluate_answer(client, item["question"], item["answer"], piece)
            got = verdict.verdict
            note = f"lines {verdict.start_line}-{verdict.end_line}: {verdict.explanation}"
        except (EvaluationError, LLMError) as e:
            got, note = "error", str(e)
        pairs[(item["label"], got)] += 1
        mark = "ok " if got == item["label"] else "XX "
        print(f"{mark} {item['id']:16} expected={item['label']:9} got={got:9} | {note[:70]}")
        if got != item["label"]:
            misses.append(f"- {item['id']}: expected {item['label']}, got {got}. {note}")

    agree = sum(n for (label, got), n in pairs.items() if label == got)
    print(f"\nModel: {settings.model}. Agreement: {agree} of {len(items)} ({100 * agree / len(items):.0f}%)\n")
    print("| expected \\ got | " + " | ".join(VERDICTS) + " | error |")
    print("|---|" + "---|" * (len(VERDICTS) + 1))
    for label in VERDICTS:
        print(f"| {label} | " + " | ".join(str(pairs[(label, got)]) for got in (*VERDICTS, "error")) + " |")
    if misses:
        print("\nDisagreements:")
        print("\n".join(misses))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit("usage: python experiments/evaluate_grader.py <path to the HW6 repository>")
    main(sys.argv[1])
