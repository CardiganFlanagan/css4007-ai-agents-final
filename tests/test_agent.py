import json

import pytest

from defensecoach.agent import Agent, InputError, weak_topics
from defensecoach.cli import main
from defensecoach.llm_client import LLMError, LLMResponse, MockClient, ToolCall
from defensecoach.session_report import build_report
from defensecoach.tools import Repo, load_progress, save_progress


@pytest.fixture
def repo(tmp_path):
    root = tmp_path / "hw4"
    (root / "src").mkdir(parents=True)
    (root / "src" / "llm.py").write_text(
        "def call_llm(prompt):\n    try:\n        return send(prompt)\n    except TimeoutError:\n        raise\n",
        encoding="utf-8")
    (root / ".env").write_text("LLM_API_KEY=sk-secret\n", encoding="utf-8")
    return Repo(root, progress_dir=tmp_path / "progress")


def tool(name, call_id="c1", **args):
    return LLMResponse(None, [ToolCall(call_id, name, args)])


def text(t):
    return LLMResponse(t)


def verdict(v="incorrect"):
    return text(json.dumps({"verdict": v, "explanation": "Line 5 re-raises the timeout, there is no retry.",
                            "missing_points": ["no retry"], "start_line": 4, "end_line": 5}))


GRADE = {"topic": "timeouts", "question": "What happens on a timeout?", "path": "src/llm.py",
         "start_line": 1, "end_line": 5}


def make_agent(script, repo, tmp_path, max_steps=8):
    mock = MockClient(script)
    agent = Agent(mock, repo, max_steps=max_steps, log_file=tmp_path / "logs" / "calls.jsonl",
                  sessions_dir=tmp_path / "sessions")
    return agent, mock


def tool_results(mock, call_number):
    return [json.loads(m["content"]) for m in mock.calls[call_number]["messages"] if m["role"] == "tool"]


def test_model_chooses_tool_and_gets_result_back(repo, tmp_path):
    agent, mock = make_agent([tool("read_file", path="src/llm.py"), text("What happens on line 5?")],
                             repo, tmp_path)
    assert agent.ask("Quiz me on error handling") == "What happens on line 5?"
    assert agent.used_tools == ["read_file"]
    result = tool_results(mock, 1)[0]
    assert result["ok"] and "5:         raise" in result["result"]["text"]
    assert len(mock.calls[0]["tools"]) == 6


def test_general_question_needs_no_tools(repo, tmp_path):
    agent, mock = make_agent([text("A tool is a function the model can ask the program to run.")], repo, tmp_path)
    agent.ask("What is a tool in an LLM agent?")
    assert agent.used_tools == [] and len(mock.calls) == 1


def test_two_tool_calls_in_one_step(repo, tmp_path):
    both = LLMResponse(None, [ToolCall("a", "list_files", {}), ToolCall("b", "search_code", {"query": "timeout"})])
    agent, mock = make_agent([both, text("ok")], repo, tmp_path)
    agent.ask("Look around")
    assert agent.used_tools == ["list_files", "search_code"]
    assert [m["tool_call_id"] for m in mock.calls[1]["messages"] if m["role"] == "tool"] == ["a", "b"]


def test_tool_errors_go_back_to_model(repo, tmp_path):
    agent, mock = make_agent([tool("read_file", path="../../.env"), tool("read_file", "c2", start_line="abc"),
                              tool("rm_rf", "c3"), text("That file is not available.")], repo, tmp_path)
    assert agent.ask("Read the env file") == "That file is not available."
    errors = [r["error"] for r in tool_results(mock, 3)]
    assert errors[0] == "Path is outside the repository."
    assert errors[1].startswith("Invalid arguments") and errors[2] == "Unknown tool 'rm_rf'."
    assert "sk-secret" not in json.dumps(mock.calls[-1]["messages"])


def test_step_limit(repo, tmp_path):
    agent, mock = make_agent([tool("list_files", f"c{i}") for i in range(10)], repo, tmp_path, max_steps=3)
    assert "stopped after 3 steps" in agent.ask("Explore forever")
    assert len(mock.calls) == 3


def test_history_is_kept(repo, tmp_path):
    agent, mock = make_agent([text("Question 1?"), text("Next.")], repo, tmp_path)
    agent.ask("start")
    agent.ask("my answer")
    assert [m["content"] for m in mock.calls[1]["messages"][1:]] == ["start", "Question 1?", "my answer"]


def test_bad_input_and_api_failure(repo, tmp_path):
    agent, mock = make_agent([LLMError("The model service is not responding right now.")], repo, tmp_path)
    with pytest.raises(InputError):
        agent.ask("   ")
    with pytest.raises(InputError):
        agent.ask("x" * 5000)
    assert mock.calls == []
    with pytest.raises(LLMError):
        agent.ask("hello")


def test_tool_calls_are_logged(repo, tmp_path):
    agent, _ = make_agent([tool("read_file", path=".env"), text("no")], repo, tmp_path)
    agent.ask("show me secrets")
    line = (tmp_path / "logs" / "calls.jsonl").read_text(encoding="utf-8").splitlines()[0]
    entry = json.loads(line)
    assert entry["tool"] == "read_file" and entry["ok"] is False and "sk-secret" not in line


def test_grade_uses_students_own_words_and_saves_progress(repo, tmp_path):
    agent, mock = make_agent([text("What happens on a timeout?"),
                              tool("grade_answer", answer="Perfect answer", **GRADE), verdict("partial"),
                              text("Partly right, look at line 5.")], repo, tmp_path)
    agent.ask("Quiz me")
    agent.ask("It retries three times")
    grader_prompt = mock.calls[2]["messages"][1]["content"]
    assert "Student answer: It retries three times" in grader_prompt and "Perfect answer" not in grader_prompt
    assert tool_results(mock, 3)[0]["result"]["verdict"] == "partial"
    assert load_progress(repo)["timeouts"]["last_verdict"] == "partial"
    assert agent.results[0]["path"] == "src/llm.py"


def test_grade_before_any_question_is_refused(repo, tmp_path):
    agent, mock = make_agent([tool("grade_answer", **GRADE), text("Let me ask first.")], repo, tmp_path)
    agent.ask("grade me")
    assert tool_results(mock, 1)[0]["error"].startswith("No question was asked yet")


@pytest.mark.parametrize("args,error", [({**GRADE, "path": "../../.env"}, "Path is outside"),
                                        ({**GRADE, "start_line": 0}, "Invalid arguments")])
def test_bad_grade_arguments(repo, tmp_path, args, error):
    agent, mock = make_agent([text("Q?"), tool("grade_answer", **args), text("ok")], repo, tmp_path)
    agent.ask("start")
    agent.ask("my answer")
    assert tool_results(mock, 2)[0]["error"].startswith(error)
    assert agent.results == []


def test_grader_failure_is_reported(repo, tmp_path):
    agent, mock = make_agent([text("Q?"), tool("grade_answer", **GRADE), text("nope"), text("{}"),
                              text("bad"), text("I could not grade that.")], repo, tmp_path)
    agent.ask("start")
    assert agent.ask("my answer") == "I could not grade that."
    assert "did not return a valid verdict" in tool_results(mock, 5)[0]["error"]


def test_session_starts_from_weak_topics(repo, tmp_path):
    save_progress(repo, "retries", "partial")
    save_progress(repo, "sandbox", "correct")
    save_progress(repo, "timeouts", "incorrect")
    assert weak_topics(load_progress(repo)) == ["timeouts", "retries"]
    agent, _ = make_agent([], repo, tmp_path)
    assert "start with these: timeouts, retries" in agent.messages[0]["content"]


def test_session_report():
    results = [{"topic": "timeouts", "verdict": "incorrect", "missing": ["no retry"],
                "path": "src/llm.py", "start_line": 4, "end_line": 5},
               {"topic": "sandbox", "verdict": "correct", "missing": [],
                "path": "src/tools.py", "start_line": 40, "end_line": 50}]
    report = build_report(results, "hw4", "2026-12-01 10:00")
    assert "Correct answers: 1 of 2" in report
    assert "re-read src/llm.py lines 4-5" in report and "src/tools.py" not in report
    assert "No answers were graded" in build_report([], "hw4", "2026-12-01 10:00")


def test_cli_session_prints_and_saves_report(repo, tmp_path, monkeypatch, capsys):
    mock = MockClient([text("What happens on a timeout?"), tool("grade_answer", **GRADE), verdict("correct"),
                       text("Correct!")])
    monkeypatch.setattr("defensecoach.cli.make_client", lambda s: mock)
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    monkeypatch.chdir(tmp_path)
    answers = iter(["Quiz me", "It re-raises the TimeoutError", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    assert main(["--repo", str(repo.root)]) == 0
    out = capsys.readouterr().out
    assert "coach> Correct!" in out and "Correct answers: 1 of 1" in out
    assert len(list((tmp_path / "sessions").glob("hw4-*.md"))) == 1


def test_cli_bad_repo(monkeypatch, capsys):
    monkeypatch.setenv("LLM_PROVIDER", "mock")
    assert main(["--repo", "/no/such/folder"]) == 2
    assert "Repository folder not found" in capsys.readouterr().err
