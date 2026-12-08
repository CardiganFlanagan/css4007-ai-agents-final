import json
import time
from dataclasses import dataclass, field

import openai

from .config import BASE_URLS

TIMEOUT = 60
MAX_RETRIES = 2
TEMPORARY_ERRORS = (openai.APITimeoutError, openai.APIConnectionError,
                    openai.RateLimitError, openai.InternalServerError)


@dataclass
class ToolCall:
    id: str
    name: str
    arguments: dict
    error: str | None = None  # set when the model sent arguments that are not a JSON object


@dataclass
class LLMResponse:
    text: str | None
    tool_calls: list = field(default_factory=list)


class LLMError(Exception):
    pass


class OpenAIClient:
    def __init__(self, settings, sdk=None, sleep=time.sleep):
        self.model = settings.model
        self.sleep = sleep
        if sdk is None:
            sdk = openai.OpenAI(api_key=settings.api_key, base_url=BASE_URLS[settings.provider],
                                timeout=TIMEOUT, max_retries=0)
        self.sdk = sdk

    def complete(self, messages, tools=None, json_mode=False):
        request = {"model": self.model, "messages": messages}
        if tools:
            request["tools"] = tools
            request["tool_choice"] = "auto"
        if json_mode:
            request["response_format"] = {"type": "json_object"}

        for attempt in range(1, MAX_RETRIES + 2):
            try:
                raw = self.sdk.chat.completions.create(**request)
                return parse_response(raw)
            except TEMPORARY_ERRORS:
                if attempt == MAX_RETRIES + 1:
                    raise LLMError("The model service is not responding right now. Try again in a minute.")
                self.sleep(attempt)
            except openai.AuthenticationError:
                raise LLMError("The API key was rejected. Check LLM_API_KEY in .env.")
            except openai.NotFoundError:
                raise LLMError(f"Model '{self.model}' was not found. Check LLM_MODEL in .env.")
            except openai.APIError as e:
                raise LLMError(f"The provider rejected the request ({type(e).__name__}: {e.message[:200]}).")


def parse_response(raw):
    if not raw.choices:
        raise LLMError("The model returned an empty response.")
    message = raw.choices[0].message

    tool_calls = []
    for call in message.tool_calls or []:
        # Broken arguments do not stop the turn: the agent sends the error back so the model can fix the call.
        error = None
        try:
            args = json.loads(call.function.arguments or "{}")
        except json.JSONDecodeError:
            args, error = {}, "Arguments were not valid JSON. Call the tool again with a JSON object."
        if not isinstance(args, dict):
            args, error = {}, "Arguments must be a JSON object."
        tool_calls.append(ToolCall(call.id, call.function.name, args, error))

    text = (message.content or "").strip()
    if not text and not tool_calls:
        raise LLMError("The model returned neither text nor a tool call.")
    return LLMResponse(text or None, tool_calls)


class MockClient:
    def __init__(self, answers=None):
        self.answers = list(answers or [])
        self.calls = []

    def complete(self, messages, tools=None, json_mode=False):
        self.calls.append({"messages": list(messages), "tools": tools, "json_mode": json_mode})
        if not self.answers:
            return LLMResponse(f"[mock] I received: {messages[-1]['content'][:80]}")
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


def make_client(settings):
    if settings.provider == "mock":
        return MockClient()
    return OpenAIClient(settings)
