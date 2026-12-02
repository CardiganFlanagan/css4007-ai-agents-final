from datetime import datetime
from pathlib import Path


def build_report(results, repo_name, date):
    lines = [f"# Session report: {repo_name}", "", f"Date: {date}", ""]
    if not results:
        lines.append("No answers were graded in this session.")
        return "\n".join(lines) + "\n"

    correct = sum(1 for r in results if r["verdict"] == "correct")
    lines.append(f"Correct answers: {correct} of {len(results)}")
    lines.append("")
    for r in results:
        lines.append(f"- {r['topic']}: {r['verdict']}")
        if r["verdict"] != "correct":
            lines.append(f"    - re-read {r['path']} lines {r['start_line']}-{r['end_line']}")
            for point in r["missing"]:
                lines.append(f"    - {point}")
    return "\n".join(lines) + "\n"


def save_report(results, repo_name, folder):
    now = datetime.now()
    text = build_report(results, repo_name, now.strftime("%Y-%m-%d %H:%M"))
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{repo_name}-{now.strftime('%Y-%m-%d-%H%M')}.md"
    path.write_text(text, encoding="utf-8")
    return text, path
