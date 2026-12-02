import os
from dataclasses import dataclass

from dotenv import load_dotenv

BASE_URLS = {
    "openai": "https://api.openai.com/v1",
    "gemini": "https://generativelanguage.googleapis.com/v1beta/openai/",
    "groq": "https://api.groq.com/openai/v1",
}


class ConfigError(Exception):
    pass


@dataclass
class Settings:
    provider: str
    api_key: str
    model: str

    def __repr__(self):
        return f"Settings(provider={self.provider}, model={self.model}, api_key=***)"


def load_settings(env=None):
    if env is None:
        load_dotenv()
        env = os.environ

    provider = env.get("LLM_PROVIDER", "openai").strip().lower()
    api_key = env.get("LLM_API_KEY", "").strip()
    model = env.get("LLM_MODEL", "").strip()

    if provider == "mock":
        return Settings("mock", "", "mock-model")
    if provider not in BASE_URLS:
        raise ConfigError(f"Unknown LLM_PROVIDER '{provider}'. Use openai, gemini, groq or mock.")
    if not api_key:
        raise ConfigError("LLM_API_KEY is empty. Copy .env.example to .env and add your key.")
    if not model:
        raise ConfigError("LLM_MODEL is empty. Set it in .env.")
    return Settings(provider, api_key, model)
