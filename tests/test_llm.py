from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.llm.base import FakeLLMProvider, LLMProviderError
from app.llm.claude_provider import AnthropicProvider
from app.llm.factory import get_llm_provider
from app.llm.openai_provider import OpenAIProvider


@pytest.mark.parametrize(
    ("provider_name", "provider_type"),
    [
        ("openai", OpenAIProvider),
        ("anthropic", AnthropicProvider),
        ("fake", FakeLLMProvider),
    ],
)
def test_llm_provider_factory_resolves_each_provider(
    monkeypatch, provider_name, provider_type
):
    monkeypatch.setattr(
        "app.llm.factory.get_settings",
        lambda: SimpleNamespace(llm_provider=provider_name),
    )
    assert isinstance(get_llm_provider(), provider_type)


@pytest.mark.parametrize(
    ("app_secret", "admin_token"),
    [
        ("change-me", "configured-admin"),
        ("short", "configured-admin"),
        ("s" * 32, ""),
    ],
)
def test_nonlocal_settings_reject_unsafe_secrets(app_secret, admin_token):
    with pytest.raises(ValueError):
        Settings(
            database_url="postgresql://localhost/test",
            app_env="production",
            app_secret=app_secret,
            admin_token=admin_token,
        )


def test_nonlocal_settings_accept_strong_secrets():
    settings = Settings(
        database_url="postgresql://localhost/test",
        app_env="staging",
        app_secret="s" * 32,
        admin_token="admin-token",
    )
    assert settings.app_env == "staging"


def test_openai_retries_only_bounded_transient_errors(monkeypatch):
    import app.llm.openai_provider as provider_module

    calls = []

    class FakeTransientError(Exception):
        pass

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            if len(calls) < 5:
                raise FakeTransientError()
            return None

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setattr(provider_module, "OpenAI", FakeClient)
    monkeypatch.setattr(provider_module, "APIConnectionError", FakeTransientError)
    monkeypatch.setattr(provider_module, "get_settings", lambda: SimpleNamespace(
        openai_api_key="configured",
        openai_model="test-model",
        llm_max_retries=99,
    ))
    monkeypatch.setattr(provider_module.time, "sleep", lambda _: None)
    with pytest.raises(LLMProviderError, match="^LLM is unavailable$"):
        OpenAIProvider().generate(
            [{"role": "user", "content": "hello"}],
            max_tokens=10,
            temperature=0,
            timeout=1,
        )
    assert len(calls) == 4


def test_openai_does_not_retry_nontransient_errors(monkeypatch):
    import app.llm.openai_provider as provider_module

    calls = []

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            raise ValueError("invalid request")

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setattr(provider_module, "OpenAI", FakeClient)
    monkeypatch.setattr(provider_module, "get_settings", lambda: SimpleNamespace(
        openai_api_key="configured",
        openai_model="test-model",
        llm_max_retries=3,
    ))
    with pytest.raises(LLMProviderError, match="^LLM is unavailable$"):
        OpenAIProvider().generate(
            [{"role": "user", "content": "hello"}],
            max_tokens=10,
            temperature=0,
            timeout=1,
        )
    assert len(calls) == 1


@pytest.mark.parametrize("status_code", [400, 401, 429])
def test_openai_does_not_retry_client_or_auth_errors(monkeypatch, status_code):
    import app.llm.openai_provider as provider_module

    calls = []

    class ClientStatusError(Exception):
        def __init__(self):
            self.status_code = status_code

    class Completions:
        def create(self, **kwargs):
            calls.append(kwargs)
            raise ClientStatusError()

    class FakeClient:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=Completions())

    monkeypatch.setattr(provider_module, "OpenAI", FakeClient)
    monkeypatch.setattr(provider_module, "APIStatusError", ClientStatusError)
    monkeypatch.setattr(provider_module, "get_settings", lambda: SimpleNamespace(
        openai_api_key="configured",
        openai_model="test-model",
        llm_max_retries=3,
    ))
    with pytest.raises(LLMProviderError, match="^LLM is unavailable$"):
        OpenAIProvider().generate(
            [{"role": "user", "content": "hello"}],
            max_tokens=10,
            temperature=0,
            timeout=1,
        )
    assert len(calls) == 1


def test_anthropic_uses_configured_model_and_disables_sdk_retries(monkeypatch):
    import app.llm.claude_provider as provider_module

    calls = {}

    class Messages:
        def create(self, **kwargs):
            calls["request"] = kwargs
            return SimpleNamespace(
                content=[SimpleNamespace(type="text", text="answer")],
                usage=SimpleNamespace(input_tokens=2, output_tokens=3),
            )

    class FakeClient:
        def __init__(self, **kwargs):
            calls["client"] = kwargs
            self.messages = Messages()

    monkeypatch.setattr(provider_module, "Anthropic", FakeClient)
    monkeypatch.setattr(provider_module, "get_settings", lambda: SimpleNamespace(
        anthropic_api_key="configured",
        anthropic_model="selected-model",
        llm_max_retries=3,
    ))
    result = provider_module.AnthropicProvider().generate(
        [{"role": "user", "content": "hello"}],
        max_tokens=10,
        temperature=0,
        timeout=1,
    )
    assert calls["client"]["max_retries"] == 0
    assert calls["request"]["model"] == "selected-model"
    assert result[0] == "answer"
    assert result[1].input_tokens == 2
