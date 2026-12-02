from types import SimpleNamespace

import httpx
import openai
import pytest

from defensecoach.config import ConfigError, load_settings
from defensecoach.llm_client import LLMError, MockClient, OpenAIClient, ToolCall

REQ = httpx.Request("POST", "https://example.test/chat/completions")


def settings(**over):
    env = {"LLM_PROVIDER": "openai", "LLM_API_KEY": "test-key", "LLM_MODEL": "test-model", **over}
    return load_settings(env)


def completion(content=None, tool_calls=None):
    message = SimpleNamespace(content=content, tool_calls=tool_calls)
    return SimpleNamespace(choices=[SimpleNamespace(message=message)])


class FakeSDK:
    def __init__(self, *outcomes):
        self.outcomes = list(outcomes)
        self.requests = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self.create))

    def create(self, **request):
        self.requests.append(request)
        item = self.outcomes.pop(0)
        if isinstance(item, Exception):
            raise item
        return item


def client_with(*outcomes):
    sdk = FakeSDK(*outcomes)
    sleeps = []
    return OpenAIClient(settings(), sdk=sdk, sleep=sleeps.append), sdk, sleeps


def test_missing_key_and_unknown_provider():
    with pytest.raises(ConfigError, match="LLM_API_KEY"):
        load_settings({"LLM_PROVIDER": "openai", "LLM_MODEL": "m"})
    with pytest.raises(ConfigError, match="Unknown LLM_PROVIDER"):
        load_settings({"LLM_PROVIDER": "skynet"})


def test_mock_needs_no_key_and_key_is_hidden():
    assert load_settings({"LLM_PROVIDER": "mock"}).provider == "mock"
    assert "super-secret" not in repr(settings(LLM_API_KEY="super-secret"))


def test_text_answer():
    client, sdk, _ = client_with(completion("What does call_llm do on timeout?"))
    assert client.complete([{"role": "user", "content": "quiz me"}]).text == "What does call_llm do on timeout?"
    assert sdk.requests[0]["model"] == "test-model"


def test_tool_call_is_parsed_and_model_chooses():
    call = SimpleNamespace(id="c1", function=SimpleNamespace(name="read_file", arguments='{"path": "a.py"}'))
    client, sdk, _ = client_with(completion(None, [call]))
    response = client.complete([{"role": "user", "content": "x"}], tools=[{"type": "function"}])
    assert response.tool_calls == [ToolCall("c1", "read_file", {"path": "a.py"})]
    assert sdk.requests[0]["tool_choice"] == "auto"


def test_broken_tool_arguments_and_empty_answer():
    bad_call = SimpleNamespace(id="c1", function=SimpleNamespace(name="read_file", arguments="{not json"))
    client, _, _ = client_with(completion(None, [bad_call]), completion("   "))
    with pytest.raises(LLMError, match="invalid JSON"):
        client.complete([{"role": "user", "content": "x"}])
    with pytest.raises(LLMError, match="neither text nor a tool call"):
        client.complete([{"role": "user", "content": "x"}])


def test_timeout_is_retried():
    client, sdk, sleeps = client_with(openai.APITimeoutError(request=REQ), completion("ok"))
    assert client.complete([{"role": "user", "content": "x"}]).text == "ok"
    assert len(sdk.requests) == 2 and sleeps == [1]


def test_gives_up_after_three_attempts():
    def rate_limit():
        return openai.RateLimitError("slow down", response=httpx.Response(429, request=REQ), body=None)
    client, sdk, sleeps = client_with(rate_limit(), rate_limit(), rate_limit())
    with pytest.raises(LLMError, match="not responding"):
        client.complete([{"role": "user", "content": "x"}])
    assert len(sdk.requests) == 3 and sleeps == [1, 2]


def test_bad_key_is_not_retried():
    error = openai.AuthenticationError("bad key", response=httpx.Response(401, request=REQ), body=None)
    client, sdk, _ = client_with(error, completion("never"))
    with pytest.raises(LLMError, match="API key was rejected"):
        client.complete([{"role": "user", "content": "x"}])
    assert len(sdk.requests) == 1


def test_mock_client_keeps_a_copy_of_messages():
    mock = MockClient()
    messages = [{"role": "user", "content": "hi"}]
    mock.complete(messages)
    messages.append({"role": "assistant", "content": "later"})
    assert len(mock.calls[0]["messages"]) == 1
