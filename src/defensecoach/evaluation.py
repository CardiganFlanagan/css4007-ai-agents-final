from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from .prompts import EVALUATOR_PROMPT
from .tools import short_error

MAX_ATTEMPTS = 3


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


def evaluate_answer(client, question, answer, piece):
    code = f"File {piece['path']}, lines {piece['start_line']}-{piece['end_line']}:\n{piece['text']}"
    messages = [
        {"role": "system", "content": EVALUATOR_PROMPT},
        {"role": "user", "content": f"{code}\n\nQuestion: {question}\n\nStudent answer: {answer}"},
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
