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
        self.last_question = ""  # the agent's last reply: what the student is answering
        self.graded = False
        self.test_runs = 0
        self.read_pieces = []  # (path, start_line, end_line) the model has read in this session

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
                self.last_question = response.text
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
        result = execute(self.repo, call.name, call.arguments)
        if call.name == "read_file" and result["ok"]:
            r = result["result"]
            self.read_pieces.append((r["path"], r["start_line"], r["end_line"]))
        return result

    def has_read(self, piece):
        return any(path == piece["path"] and start <= piece["start_line"] and piece["end_line"] <= end
                   for path, start, end in self.read_pieces)

    def grade(self, args):
        if not self.last_question:
            return {"ok": False, "error": "No question was asked yet, so there is no answer to grade."}
        if self.graded:
            return {"ok": False, "error": "The student's last message is already graded. Wait for a new answer."}
        try:
            a = GradeAnswerArgs.model_validate(args)
            piece = read_file(self.repo, a.path, a.start_line, a.end_line)
            if not self.has_read(piece):
                # In a live test the model asked a quiz question without reading any code and graded it
                # against README.md line 1. A question must be about code the model has really read.
                return {"ok": False, "error": f"You have not read {piece['path']} lines {piece['start_line']}-"
                                              f"{piece['end_line']} in this session. Read the code with read_file, "
                                              "and ask about how it works."}
            # Both the question and the answer come from the conversation, not from the model's arguments:
            # in a live demo the model graded the answer against a different question than it had asked.
            verdict = evaluate_answer(self.client, self.last_question[-1500:], self.last_answer, piece)
        except ValidationError as e:
            return {"ok": False, "error": "Invalid arguments: " + short_error(e)}
        except (ToolError, EvaluationError) as e:
            return {"ok": False, "error": str(e)}

        self.graded = True
        earlier_misses = sum(1 for r in self.results if r["topic"] == a.topic and r["verdict"] != "correct")
        save_progress(self.repo, a.topic, verdict.verdict, "; ".join(verdict.missing_points)[:300])
        self.results.append({"topic": a.topic, "verdict": verdict.verdict, "missing": verdict.missing_points,
                             "path": piece["path"], "start_line": verdict.start_line, "end_line": verdict.end_line})
        return {"ok": True, "result": verdict.model_dump(),
                "next_step": next_step(verdict, earlier_misses)}

    def finish(self):
        return save_report(self.results, self.repo.root.name, self.sessions_dir)

    def log(self, step, call, result):
        if self.verbose:
            error = f" ({result['error']})" if not result["ok"] else ""
            print(f"  [step {step}] {call.name} {call.arguments} -> ok={result['ok']}{error}")
        if self.log_file is None:
            return
        entry = {"time": datetime.now().isoformat(timespec="seconds"), "step": step, "tool": call.name,
                 "args": call.arguments, "ok": result["ok"], "error": result.get("error")}
        self.log_file.parent.mkdir(parents=True, exist_ok=True)
        with open(self.log_file, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")


def next_step(verdict, earlier_misses):
    # In live tests the model often retold the whole explanation before the student could retry,
    # so the program, not only the prompt, says what to do after each verdict.
    if verdict.verdict == "correct":
        return "Say it is correct, then ask a deeper question on this topic or a new one."
    if earlier_misses == 0:
        return (f"Do not tell the explanation yet. Give a short hint (lines {verdict.start_line}-{verdict.end_line}) "
                "and ask the same question again. If the student gave up, explain briefly and ask a new question.")
    return "Now explain the answer briefly using the explanation, then ask a new question."


def assistant_message(response):
    calls = []
    for call in response.tool_calls:
        calls.append({"id": call.id, "type": "function",
                      "function": {"name": call.name, "arguments": json.dumps(call.arguments)}})
    return {"role": "assistant", "content": response.text, "tool_calls": calls}
