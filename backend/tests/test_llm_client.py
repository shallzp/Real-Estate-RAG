import logging
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from groq import APIConnectionError, APIStatusError, APITimeoutError, RateLimitError
from pydantic import SecretStr

from app.core.config import settings
from app.llm.client import (
    LLMClient,
    LLMConfigurationError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)


class StubCompletions:
    def __init__(self) -> None:
        self.arguments: dict[str, Any] | None = None

    def create(self, **kwargs: Any) -> Any:
        self.arguments = kwargs
        return SimpleNamespace(
            choices=[
                SimpleNamespace(
                    message=SimpleNamespace(content='{"answer":"ok","citations":[]}')
                )
            ]
        )


def test_groq_client_returns_content_and_uses_configured_model() -> None:
    completions = StubCompletions()
    sdk_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=completions,
        )
    )

    result = LLMClient(sdk_client=sdk_client).complete(
        [{"role": "user", "content": "question"}]
    )

    assert result == '{"answer":"ok","citations":[]}'
    assert completions.arguments is not None
    assert completions.arguments["model"] == settings.llm_model_name
    assert completions.arguments["response_format"] == {"type": "json_object"}


def test_missing_groq_api_key_is_reported(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "groq_api_key", SecretStr(""))

    with pytest.raises(LLMConfigurationError, match="GROQ_API_KEY"):
        LLMClient().complete([{"role": "user", "content": "question"}])


@pytest.mark.parametrize(
    ("provider_error", "expected_error"),
    [
        (
            lambda request: RateLimitError(
                "rate limited",
                response=httpx.Response(429, request=request),
                body=None,
            ),
            LLMRateLimitError,
        ),
        (lambda request: APITimeoutError(request), LLMTimeoutError),
        (
            lambda request: APIConnectionError(request=request),
            LLMProviderError,
        ),
    ],
)
def test_groq_failures_are_mapped_to_explicit_errors(
    provider_error: Any,
    expected_error: type[Exception],
) -> None:
    class FailingCompletions:
        def create(self, **kwargs: Any) -> Any:
            request = httpx.Request("POST", "https://api.groq.com")
            raise provider_error(request)

    sdk_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=FailingCompletions(),
        )
    )

    with pytest.raises(expected_error):
        LLMClient(sdk_client=sdk_client).complete(
            [{"role": "user", "content": "question"}]
        )


def test_groq_status_error_logs_status_and_request_id(
    caplog: pytest.LogCaptureFixture,
) -> None:
    request = httpx.Request("POST", "https://api.groq.com")
    response = httpx.Response(
        401,
        request=request,
        headers={"x-request-id": "req_test"},
    )
    status_error = APIStatusError(
        "unauthorized",
        response=response,
        body={"error": "unauthorized"},
    )

    class FailingCompletions:
        def create(self, **kwargs: Any) -> Any:
            raise status_error

    sdk_client = SimpleNamespace(
        chat=SimpleNamespace(
            completions=FailingCompletions(),
        )
    )

    with caplog.at_level(logging.WARNING, logger="app.llm.client"):
        with pytest.raises(LLMProviderError):
            LLMClient(sdk_client=sdk_client).complete(
                [{"role": "user", "content": "question"}]
            )

    assert "status=401" in caplog.text
    assert "request_id=req_test" in caplog.text
    assert "unauthorized" not in caplog.text
