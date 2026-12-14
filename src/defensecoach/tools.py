import fnmatch
import json
import re
import subprocess
import sys
from pathlib import Path

from pydantic import BaseModel, ConfigDict, Field, ValidationError

HIDDEN_FOLDERS = {".git", ".venv", "venv", "node_modules", "__pycache__", ".pytest_cache", "logs", "progress", "sessions"}
SECRET_FILES = [".env", ".env.*", "*.pem", "*.key", "id_rsa*", "*.p12", "secrets.*"]
MAX_FILES = 200
MAX_LINES = 300
MAX_FILE_SIZE = 1_000_000
TEST_TIMEOUT = 120
VERDICTS = ("correct", "partial", "incorrect")

# Keys written inside ordinary files: OpenAI/Anthropic, Google, Groq, GitHub, AWS.
API_KEY = re.compile(r"\b(sk-[\w-]{20,}|AIza[\w-]{30,}|gsk_\w{20,}|gh[pousr]_\w{20,}|github_pat_\w{20,}|AKIA[0-9A-Z]{16})")
# api_key = "...", PASSWORD: '...', token="..."
SECRET_VALUE = re.compile(r"(?i)(\w*(?:api_?key|secret|password|passwd|token)\w*\s*[:=]\s*)([\"'])[^\"'\s]{8,}\2")


class ToolError(Exception):
    pass


def hide_secrets(text):
    text = API_KEY.sub("[HIDDEN]", text)
    return SECRET_VALUE.sub(r"\1\2[HIDDEN]\2", text)


def is_secret(filename):
    if filename == ".env.example":
        return False
    for pattern in SECRET_FILES:
        if fnmatch.fnmatch(filename.lower(), pattern):
            return True
    return False


class Repo:
    def __init__(self, folder, progress_dir="progress"):
        self.root = Path(folder).resolve()
        if not self.root.is_dir():
            raise ToolError(f"Repository folder not found: {folder}")
        self.progress_file = Path(progress_dir) / f"{self.root.name}.json"
        self.test_command = [sys.executable, "-m", "pytest", "-q"]
        self.test_timeout = TEST_TIMEOUT

    def safe_path(self, path):
        path = (path or ".").strip().replace("\\", "/")
        if path.startswith("/") or Path(path).is_absolute() or path[1:2] == ":":
            raise ToolError("Only paths relative to the repository are allowed.")

        full_path = (self.root / path).resolve()
        if full_path != self.root and self.root not in full_path.parents:
            raise ToolError("Path is outside the repository.")

        parts = full_path.relative_to(self.root).parts
        if any(part in HIDDEN_FOLDERS for part in parts):
            raise ToolError("This folder is not available.")
        if parts and is_secret(parts[-1]):
            raise ToolError("Access to secret files is not allowed.")
        return full_path

    def relative(self, path):
        return path.relative_to(self.root).as_posix()

    def all_files(self, folder):
        files = []
        for path in sorted(folder.rglob("*")):
            parts = path.relative_to(self.root).parts
            if any(part in HIDDEN_FOLDERS for part in parts) or is_secret(path.name):
                continue
            if path.is_symlink() and self.root not in path.resolve().parents:
                continue
            if path.is_file():
                files.append(path)
        return files


def read_text(path):
    try:
        if path.stat().st_size > MAX_FILE_SIZE:
            raise ToolError("File is too large to read.")
        data = path.read_bytes()
    except OSError as e:
        raise ToolError(f"Could not read the file ({e.strerror}).")
    if b"\x00" in data[:4096]:
        raise ToolError("This is a binary file, not source code.")
    try:
        return hide_secrets(data.decode("utf-8"))
    except UnicodeDecodeError:
        raise ToolError("File is not valid UTF-8 text.")


def list_files(repo, subdir=".", pattern="*"):
    folder = repo.safe_path(subdir)
    if not folder.is_dir():
        raise ToolError(f"Not a folder: {subdir}")
    files = [repo.relative(p) for p in repo.all_files(folder) if fnmatch.fnmatch(p.name, pattern)]
    return {"files": files[:MAX_FILES], "total": len(files)}


def read_file(repo, path, start_line=1, end_line=None):
    file = repo.safe_path(path)
    if not file.is_file():
        raise ToolError(f"File not found: {path}")
    if end_line is not None and end_line < start_line:
        raise ToolError("end_line must be >= start_line.")

    lines = read_text(file).splitlines()
    total = len(lines)
    if total > 0 and start_line > total:
        raise ToolError(f"start_line {start_line} is past the end of the file ({total} lines).")

    last = min(end_line or total, total, start_line + MAX_LINES - 1)
    text = "\n".join(f"{n}: {lines[n - 1]}" for n in range(start_line, last + 1))
    return {"path": repo.relative(file), "start_line": start_line, "end_line": last,
            "total_lines": total, "text": text}


def search_code(repo, query, max_results=20):
    matches = []
    for file in repo.all_files(repo.root):
        try:
            text = read_text(file)
        except ToolError:
            continue
        for n, line in enumerate(text.splitlines(), start=1):
            if query.lower() in line.lower():
                matches.append({"path": repo.relative(file), "line": n, "snippet": line.strip()[:200]})
                if len(matches) == max_results:
                    return {"matches": matches, "more": True}
    return {"matches": matches, "more": False}


def run_tests(repo):
    try:
        done = subprocess.run(repo.test_command, cwd=repo.root, capture_output=True, text=True,
                              timeout=repo.test_timeout)
    except subprocess.TimeoutExpired:
        raise ToolError(f"Tests did not finish in {repo.test_timeout} seconds.")
    except FileNotFoundError:
        raise ToolError("Test command not found.")

    output = hide_secrets(done.stdout + done.stderr)
    passed = re.search(r"(\d+) passed", output)
    failed = re.search(r"(\d+) failed", output)
    return {"exit_code": done.returncode,
            "passed": int(passed.group(1)) if passed else 0,
            "failed": int(failed.group(1)) if failed else 0,
            "output_tail": output[-1500:]}


def load_progress(repo):
    try:
        data = json.loads(repo.progress_file.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # missing file, broken JSON, not UTF-8
        return {}
    if not isinstance(data, dict):
        return {}
    # Skip broken entries (e.g. after editing the file by hand) instead of crashing later.
    return {topic: entry for topic, entry in data.items()
            if isinstance(entry, dict) and entry.get("last_verdict") in VERDICTS
            and isinstance(entry.get("attempts"), int)}


def save_progress(repo, topic, verdict, note=""):
    progress = load_progress(repo)
    attempts = progress.get(topic, {}).get("attempts", 0) + 1
    progress[topic] = {"attempts": attempts, "last_verdict": verdict, "note": note}
    repo.progress_file.parent.mkdir(parents=True, exist_ok=True)
    repo.progress_file.write_text(json.dumps(progress, ensure_ascii=False, indent=2), encoding="utf-8")


class Args(BaseModel):
    # Unknown arguments are an error, not silently ignored: run_tests(command="rm -rf /") is refused.
    model_config = ConfigDict(extra="forbid")


class ListFilesArgs(Args):
    subdir: str = Field(".", description="Folder relative to the repository root")
    pattern: str = Field("*", description="File name pattern, e.g. *.py")


class ReadFileArgs(Args):
    path: str = Field(min_length=1, description="File path relative to the repository root")
    start_line: int = Field(1, ge=1)
    end_line: int | None = Field(None, ge=1)


class SearchCodeArgs(Args):
    query: str = Field(min_length=2, max_length=100, description="Text to find, case-insensitive")
    max_results: int = Field(20, ge=1, le=50)


class NoArgs(Args):
    pass


class GradeAnswerArgs(Args):
    topic: str = Field(min_length=2, max_length=80, description="Short topic name, e.g. 'timeout handling'")
    path: str = Field(min_length=1, description="File the question is about")
    start_line: int = Field(ge=1)
    end_line: int = Field(ge=1)


TOOLS = {
    "list_files": (ListFilesArgs, "List source files in the student's repository."),
    "read_file": (ReadFileArgs, f"Read a file with line numbers, at most {MAX_LINES} lines per call."),
    "search_code": (SearchCodeArgs, "Find lines that contain a text in the repository."),
    "run_tests": (NoArgs, "Run the repository's tests and get passed/failed counts. Call it every time the "
                          "student says anything about their tests (they pass, they fail, there are none): "
                          "never accept such a claim without running the tests."),
    "get_progress": (NoArgs, "Get the student's results from earlier sessions by topic."),
    "grade_answer": (GradeAnswerArgs, "Grade the student's last message as an answer to your question, "
                                      "against the given lines of code. Call it right after the student "
                                      "answers. The result is saved to progress."),
}


def tool_schemas():
    schemas = []
    for name, (args_model, description) in TOOLS.items():
        schemas.append({"type": "function", "function": {
            "name": name, "description": description, "parameters": args_model.model_json_schema()}})
    return schemas


def short_error(e):
    problems = []
    for err in e.errors():
        field_name = ".".join(str(x) for x in err["loc"]) or "args"
        problems.append(f"{field_name}: {err['msg']}")
    return "; ".join(problems)


def execute(repo, name, args):
    try:
        if name == "list_files":
            a = ListFilesArgs.model_validate(args)
            result = list_files(repo, a.subdir, a.pattern)
        elif name == "read_file":
            a = ReadFileArgs.model_validate(args)
            result = read_file(repo, a.path, a.start_line, a.end_line)
        elif name == "search_code":
            a = SearchCodeArgs.model_validate(args)
            result = search_code(repo, a.query, a.max_results)
        elif name == "run_tests":
            NoArgs.model_validate(args)
            result = run_tests(repo)
        elif name == "get_progress":
            NoArgs.model_validate(args)
            result = load_progress(repo)
        else:
            return {"ok": False, "error": f"Unknown tool '{name}'."}
    except ValidationError as e:
        return {"ok": False, "error": "Invalid arguments: " + short_error(e)}
    except ToolError as e:
        return {"ok": False, "error": str(e)}
    except OSError as e:
        return {"ok": False, "error": f"File system error ({e.strerror})."}
    return {"ok": True, "result": result}
