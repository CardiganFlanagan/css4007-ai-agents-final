import os
import sys

import pytest

from defensecoach.tools import Repo, ToolError, execute, list_files, read_file, save_progress, search_code, tool_schemas


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "project"
    (root / "src").mkdir(parents=True)
    (root / "src" / "client.py").write_text(
        "def call_llm():\n    try:\n        return send()\n    except TimeoutError:\n        raise\n",
        encoding="utf-8")
    (root / "src" / "big.py").write_text("\n".join(f"x{i} = {i}" for i in range(1, 501)), encoding="utf-8")
    (root / "README.md").write_text("# Demo\nRetry logic lives in client.py\n", encoding="utf-8")
    (root / ".env").write_text("LLM_API_KEY=sk-secret\n", encoding="utf-8")
    (root / ".env.example").write_text("LLM_API_KEY=\n", encoding="utf-8")
    (root / ".git").mkdir()
    (root / ".git" / "config").write_text("[core]\n", encoding="utf-8")
    (root / "logs").mkdir()
    (root / "logs" / "tool_calls.jsonl").write_text('{"tool": "read_file"}\n', encoding="utf-8")
    (root / "logo.png").write_bytes(b"\x89PNG\x00\x00binary")
    (tmp_path / "outside.txt").write_text("secret outside repo", encoding="utf-8")
    return Repo(root, progress_dir=tmp_path / "progress")


def test_list_files_hides_secrets_and_git(repo):
    files = list_files(repo)["files"]
    assert "src/client.py" in files and ".env.example" in files
    assert ".env" not in files and not any(f.startswith((".git/", "logs/")) for f in files)
    assert list_files(repo, "src", "*.py")["files"] == ["src/big.py", "src/client.py"]


def test_read_file_numbers_lines_and_is_capped(repo):
    result = read_file(repo, "src/client.py", 4, 5)
    assert result["text"] == "4:     except TimeoutError:\n5:         raise"
    assert read_file(repo, "src/big.py")["end_line"] == 300


@pytest.mark.parametrize("path", ["../outside.txt", "src/../../outside.txt", "/etc/passwd", "C:/Windows/win.ini"])
def test_paths_outside_repo_are_rejected(repo, path):
    with pytest.raises(ToolError, match="outside|relative"):
        read_file(repo, path)


@pytest.mark.parametrize("path", [".env", "src/../.env", ".git/config"])
def test_secret_and_git_files_are_rejected(repo, path):
    with pytest.raises(ToolError, match="secret|not available"):
        read_file(repo, path)


def test_symlink_out_of_repo_is_blocked(repo, tmp_path):
    try:
        os.symlink(tmp_path / "outside.txt", repo.root / "sneaky.txt")
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available here")
    with pytest.raises(ToolError, match="outside"):
        read_file(repo, "sneaky.txt")


def test_missing_and_binary_files(repo):
    with pytest.raises(ToolError, match="not found"):
        read_file(repo, "src/nope.py")
    with pytest.raises(ToolError, match="binary"):
        read_file(repo, "logo.png")


def test_search_code(repo):
    assert search_code(repo, "timeouterror")["matches"] == [
        {"path": "src/client.py", "line": 4, "snippet": "except TimeoutError:"}]
    assert search_code(repo, "sk-secret")["matches"] == []
    assert len(search_code(repo, "x", max_results=5)["matches"]) == 5


def test_execute_returns_errors_instead_of_crashing(repo):
    for name, args in [("read_file", {"path": "src/client.py", "start_line": -1}), ("read_file", {}),
                       ("search_code", {"query": "x" * 500}), ("list_files", {"subdir": 123})]:
        result = execute(repo, name, args)
        assert result["ok"] is False and result["error"].startswith("Invalid arguments"), name
    assert execute(repo, "read_file", {"path": "../outside.txt"}) == {"ok": False, "error": "Path is outside the repository."}
    assert execute(repo, "delete_everything", {}) == {"ok": False, "error": "Unknown tool 'delete_everything'."}


def test_run_tests_counts_and_timeout(repo):
    repo.test_command = [sys.executable, "-c", "print('== 3 passed, 1 failed in 0.1s ==')"]
    result = execute(repo, "run_tests", {"command": "rm -rf /"})
    assert result["ok"] and result["result"]["passed"] == 3 and result["result"]["failed"] == 1

    repo.test_command = [sys.executable, "-c", "import time; time.sleep(5)"]
    repo.test_timeout = 1
    assert execute(repo, "run_tests", {}) == {"ok": False, "error": "Tests did not finish in 1 seconds."}


def test_progress_is_saved_and_loaded(repo):
    save_progress(repo, "timeouts", "incorrect", "no retry")
    save_progress(repo, "timeouts", "partial")
    progress = execute(Repo(repo.root, progress_dir=repo.progress_file.parent), "get_progress", {})["result"]
    assert progress["timeouts"] == {"attempts": 2, "last_verdict": "partial", "note": ""}


def test_tool_schemas():
    names = [s["function"]["name"] for s in tool_schemas()]
    assert names == ["list_files", "read_file", "search_code", "run_tests", "get_progress", "grade_answer"]
    read = tool_schemas()[1]["function"]["parameters"]
    assert read["required"] == ["path"]
