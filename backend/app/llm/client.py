"""Reusable, lazy Groq client with normalized provider errors."""

from __future__ import annotations

import logging
import threading
from collections.abc import Mapping, Sequence
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class LLMError(RuntimeError):
    """Base class for LLM configuration and provider failures."""


class LLMConfigurationError(LLMError):
    """Raised when the selected provider is not correctly configured."""


class LLMRateLimitError(LLMError):
    """Raised when the LLM provider rate-limits a request."""


class LLMTimeoutError(LLMError):
    """Raised when an LLM request times out."""


class LLMProviderError(LLMError):
    """Raised when the LLM provider cannot complete a request."""


class InvalidLLMResponseError(LLMError):
    """Raised when the LLM provider returns an unusable response."""


class LLMClient:
    """Lazily initialize and reuse the configured provider SDK client."""

    def __init__(self, sdk_client: Any | None = None) -> None:
        self._sdk_client = sdk_client
        self._injected_client = sdk_client is not None
        self._client_signature: tuple[str, str, str, float] | None = None
        self._lock = threading.Lock()

    def _get_sdk_client(self) -> Any:
        provider = settings.llm_provider.strip().casefold()
        if provider != "groq":
            raise LLMConfigurationError(
                f"LLM provider '{settings.llm_provider}' is not supported."
            )
        if self._injected_client:
            return self._sdk_client
        if settings.groq_api_key is None:
            raise LLMConfigurationError(
                "GROQ_API_KEY must be configured before generating an answer."
            )

        api_key = settings.groq_api_key.get_secret_value().strip()
        if not api_key:
            raise LLMConfigurationError(
                "GROQ_API_KEY must be configured before generating an answer."
            )

        model_name = settings.llm_model_name.strip()
        if not model_name:
            raise LLMConfigurationError("LLM_MODEL_NAME cannot be empty.")
        signature = (
            provider,
            model_name,
            api_key,
            settings.llm_timeout_seconds,
        )
        if self._sdk_client is not None and self._client_signature == signature:
            return self._sdk_client

        with self._lock:
            if self._sdk_client is not None and self._client_signature == signature:
                return self._sdk_client
            try:
                from groq import Groq
            except ImportError as error:
                raise LLMConfigurationError(
                    "The Groq SDK is not installed. Install backend requirements."
                ) from error

            try:
                self._sdk_client = Groq(
                    api_key=api_key,
                    timeout=settings.llm_timeout_seconds,
                )
            except (TypeError, ValueError) as error:
                raise LLMConfigurationError(
                    "The configured Groq client settings are invalid."
                ) from error
            self._client_signature = signature
            logger.info("Initialized Groq client for model '%s'.", model_name)
            return self._sdk_client

    def complete(self, messages: Sequence[Mapping[str, str]]) -> str:
        """Return a JSON-mode chat completion as text."""
        if not messages:
            raise ValueError("At least one message is required.")

        try:
            from groq import (
                APIConnectionError,
                APIError,
                APIStatusError,
                APITimeoutError,
                RateLimitError,
            )
        except ImportError as error:
            raise LLMConfigurationError(
                "The Groq SDK is not installed. Install backend requirements."
            ) from error

        client = self._get_sdk_client()
        try:
            response = client.chat.completions.create(
                model=settings.llm_model_name,
                messages=[dict(message) for message in messages],
                temperature=settings.llm_temperature,
                max_tokens=settings.llm_max_output_tokens,
                response_format={"type": "json_object"},
            )
        except RateLimitError as error:
            raise LLMRateLimitError("The LLM provider rate limit was reached.") from error
        except APITimeoutError as error:
            raise LLMTimeoutError("The LLM request timed out.") from error
        except APIStatusError as error:
            request_id = error.response.headers.get("x-request-id", "unavailable")
            logger.warning(
                "Groq request failed with %s (status=%d, request_id=%s).",
                type(error).__name__,
                error.status_code,
                request_id,
            )
            raise LLMProviderError("The LLM provider request failed.") from error
        except (APIConnectionError, APIError) as error:
            logger.warning("Groq request failed with %s.", type(error).__name__)
            raise LLMProviderError("The LLM provider request failed.") from error

        try:
            content = response.choices[0].message.content
        except (AttributeError, IndexError, TypeError) as error:
            raise InvalidLLMResponseError(
                "The LLM provider returned an invalid response structure."
            ) from error
        if not isinstance(content, str) or not content.strip():
            raise InvalidLLMResponseError(
                "The LLM provider returned an empty answer."
            )
        return content.strip()


llm_client = LLMClient()
