import re
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .prompts import EVALUATOR_PROMPT
from .tools import short_error

MAX_ATTEMPTS = 3
CYRILLIC = re.compile("[\u0400-\u04ff]")


class EvaluationError(Exception):
    pass


class Verdict(BaseModel):
    verdict: Literal["correct", "partial", "incorrect"]
    explanation: str = Field(min_length=10)
    missing_points: list[str] = []
    start_line: int
    end_line: int


def cut_json(text):
    start = text.find("{")
    end = text.rfind("}")
    if start == -1 or end < start:
        return text
    return text[start:end + 1]


def check_lines(verdict, piece):
    if not piece["start_line"] <= verdict.start_line <= verdict.end_line <= piece["end_line"]:
        raise ValueError(f"lines {verdict.start_line}-{verdict.end_line} are not inside the code you were given")


def answer_language(answer):
    # The model sometimes wrote its explanation in French or Spanish, so the program names the language.
    return "Russian" if CYRILLIC.search(answer) else "English"


def evaluate_answer(client, question, answer, piece):
    # Code and answer go inside tags, so the prompt can tell the grader that this text is data, not instructions.
    code = f"<code file=\"{piece['path']}\" lines=\"{piece['start_line']}-{piece['end_line']}\">\n{piece['text']}\n</code>"
    messages = [
        {"role": "system", "content": EVALUATOR_PROMPT},
        {"role": "user", "content": f"{code}\n\n<question>{question}</question>\n\n"
                                    f"<student_answer>{answer}</student_answer>\n\n"
                                    f"Write explanation and missing_points in {answer_language(answer)}."},
    ]

    for attempt in range(MAX_ATTEMPTS):
        raw = client.complete(messages, json_mode=True).text or ""
        try:
            verdict = Verdict.model_validate_json(cut_json(raw))
            check_lines(verdict, piece)
            return verdict
        except ValidationError as e:
            problem = short_error(e)
        except ValueError as e:
            problem = str(e)
        messages.append({"role": "assistant", "content": raw})
        messages.append({"role": "user", "content": f"Your JSON was rejected: {problem}. "
                                                    "Return only a corrected JSON object."})

    raise EvaluationError(f"The model did not return a valid verdict after {MAX_ATTEMPTS} attempts ({problem}).")
