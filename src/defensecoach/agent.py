import json
from datetime import datetime
from pathlib import Path

from pydantic import ValidationError

from .evaluation import EvaluationError, evaluate_answer
from .prompts import AGENT_PROMPT
from .session_report import save_report
from .tools import (GradeAnswerArgs, ToolError, execute, load_progress, read_file, save_progress,
                    short_error, tool_schemas)

MAX_STEPS = 8
MAX_INPUT_CHARS = 4000
MAX_WEAK_TOPICS = 5
MAX_TEST_RUNS = 3


class InputError(ValueError):
    pass


def check_input(text):
    text = (text or "").strip()
    if not text:
        raise InputError("Empty message. Type a question or an answer.")
    if len(text) > MAX_INPUT_CHARS:
        raise InputError(f"Message is too long ({len(text)} chars, max {MAX_INPUT_CHARS}).")
    return text


def weak_topics(progress):
    wrong = [topic for topic, entry in progress.items() if entry["last_verdict"] == "incorrect"]
    partly = [topic for topic, entry in progress.items() if entry["last_verdict"] == "partial"]
    return (wrong + partly)[:MAX_WEAK_TOPICS]


class Agent:
    def __init__(self, client, repo, max_steps=MAX_STEPS, log_file="logs/tool_calls.jsonl",
                 sessions_dir="sessions", verbose=False):
        self.client = client
        self.repo = repo
        self.max_steps = max_steps
        self.log_file = Path(log_file) if log_file else None
        self.sessions_dir = sessions_dir
        self.verbose = verbose
        self.tools = tool_schemas()
        self.used_tools = []
        self.results = []
        self.last_answer = ""
        self.asked_question = False
        self.graded = False
        self.test_runs = 0

        prompt = AGENT_PROMPT
        topics = weak_topics(load_progress(repo))
        if topics:
            prompt += "\nWeak topics from earlier sessions, start with these: " + ", ".join(topics) + "\n"
        self.messages = [{"role": "system", "content": prompt}]

    def ask(self, user_text):
        user_text = check_input(user_text)
        history_size = len(self.messages)
        self.messages.append({"role": "user", "content": user_text})
        self.last_answer = user_text
        self.graded = False
        try:
            return self.loop()
        except Exception:
            # Undo the unfinished turn. Otherwise the history could keep a tool call without its result,
            # and the API would reject every next request of the session.
            del self.messages[history_size:]
            raise

    def loop(self):
        for step in range(1, self.max_steps + 1):
            response = self.client.complete(self.messages, tools=self.tools)

            if not response.tool_calls:
                self.messages.append({"role": "assistant", "content": response.text})
                self.asked_question = True
                return response.text

            self.messages.append(assistant_message(response))
            for call in response.tool_calls:
                result = self.run_tool(call)
                self.used_tools.append(call.name)
                self.log(step, call, result)
                self.messages.append({"role": "tool", "tool_call_id": call.id,
                                      "content": json.dumps(result, ensure_ascii=False)})

        stop_text = f"I stopped after {self.max_steps} steps without a final answer. Try a more specific request."
        self.messages.append({"role": "assistant", "content": stop_text})
        return stop_text

    def run_tool(self, call):
        if call.error:
            return {"ok": False, "error": call.error}
        if call.name == "grade_answer":
            return self.grade(call.arguments)
        if call.name == "run_tests":
            if self.test_runs >= MAX_TEST_RUNS:
                return {"ok": False, "error": f"Tests were already run {MAX_TEST_RUNS} times in this session. "
                                              "Use an earlier result."}
            self.test_runs += 1
        return execute(self.repo, call.name, call.arguments)

    def grade(self, args):
        if not self.asked_question:
            return {"ok": False, "error": "No question was asked yet, so there is no answer to grade."}
        if self.graded:
            return {"ok": False, "error": "The student's last message is already graded. Wait for a new answer."}
        try:
            a = GradeAnswerArgs.model_validate(args)
            piece = read_file(self.repo, a.path, a.start_line, a.end_line)
            verdict = evaluate_answer(self.client, a.question, self.last_answer, piece)
        except ValidationError as e:
            return {"ok": False, "error": "Invalid arguments: " + short_error(e)}
        except (ToolError, EvaluationError) as e:
            return {"ok": False, "error": str(e)}

        self.graded = True
        save_progress(self.repo, a.topic, verdict.verdict, "; ".join(verdict.missing_points)[:300])
        self.results.append({"topic": a.topic, "verdict": verdict.verdict, "missing": verdict.missing_points,
                             "path": piece["path"], "start_line": verdict.start_line, "end_line": verdict.end_line})
        return {"ok": True, "result": verdict.model_dump()}

    def finish(self):
        return save_report(self.results, self.repo.root.name, self.sessions_dir)

    def log(self, step, call, result):
        if self.verbose:
            print(f"  [step {step}] {call.name} {call.arguments} -> ok={result['ok']}")
        if self.log_file is None:
            return
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "step": step, "tool": call.name,
                 "args": call.arguments, "ok": result["ok"], "error": result.get("error")}
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def assistant_message(response):
    calls = []
    for call in response.tool_calls:
        calls.append({"id": call.id, "type": "function",
                      "function": {"name": call.name, "arguments": json.dumps(call.arguments)}})
    return {"role": "assistant", "content": response.text, "tool_calls": calls}
