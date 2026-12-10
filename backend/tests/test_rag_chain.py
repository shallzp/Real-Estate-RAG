import json
from typing import Any

import pytest

from app.llm.client import LLMRateLimitError
from app.rag import chain
from app.rag.chain import (
    INSUFFICIENT_INFORMATION_ANSWER,
    InvalidLLMResponseError,
    answer_question,
    generate_answer,
)
from app.rag.prompt import PromptContextError
from app.rag.response_formatter import INVALID_CITATIONS_ANSWER


@pytest.fixture
def retrieved_properties() -> list[dict[str, Any]]:
    return [
        {
            "property_id": "P-101",
            "document": (
                "Property Type: Apartment. Bedrooms: 2. Bathrooms: 2. "
                "Rental Price: 2500. Location: Guildford."
            ),
            "metadata": {
                "property_id": "P-101",
                "dataset_id": "dataset-1",
                "type": "Apartment",
                "bedrooms": 2,
                "bathrooms": 2,
                "price": 2500,
                "address": "Guildford",
            },
            "distance": 0.12,
            "dataset_id": "dataset-1",
        }
    ]


class StubLLMClient:
    def __init__(self, response: str | Exception) -> None:
        self.response = response
        self.messages: list[dict[str, str]] | None = None

    def complete(self, messages: list[dict[str, str]]) -> str:
        self.messages = messages
        if isinstance(self.response, Exception):
            raise self.response
        return self.response


def test_normal_query_returns_answer_and_validated_sources(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    question = "What is the rental price and how many bedrooms?"
    llm = StubLLMClient(
        json.dumps(
            {
                "answer": "The apartment has two bedrooms and a rental price of 2500 [1].",
                "citations": [1],
            }
        )
    )
    calls: dict[str, Any] = {}

    def retrieve(**kwargs: Any) -> list[dict[str, Any]]:
        calls.update(kwargs)
        return retrieved_properties

    monkeypatch.setattr(chain, "retrieve_properties", retrieve)
    monkeypatch.setattr(chain, "llm_client", llm)

    result = answer_question(question, "dataset-1")

    assert calls["query"] == question
    assert result["answer"] == (
        "The apartment has two bedrooms and a rental price of 2500 "
        "[P-101]."
    )
    assert result["sources"][0]["metadata"] == retrieved_properties[0]["metadata"]
    assert result["sources"][0]["record_id"] == "dataset-1:P-101"
    assert result["sources"][0]["content"] == retrieved_properties[0]["document"]
    assert result["retrieved_count"] == 1
    assert result["status"] == "success"
    assert llm.messages is not None
    assert "P-101" not in llm.messages[1]["content"]
    assert "only the supplied property context" in llm.messages[0]["content"].lower()


def test_no_matching_records_skip_the_llm(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    class UnexpectedLLMClient:
        def complete(self, messages: list[dict[str, str]]) -> str:
            raise AssertionError("LLM must not be called for empty retrieval.")

    monkeypatch.setattr(chain, "retrieve_properties", lambda **kwargs: [])
    monkeypatch.setattr(chain, "llm_client", UnexpectedLLMClient())

    result = answer_question("Find a property", "empty-dataset")

    assert result == {
        "answer": INSUFFICIENT_INFORMATION_ANSWER,
        "sources": [],
        "retrieved_count": 0,
        "status": "insufficient_information",
    }


def test_missing_property_information_is_reported_without_invention(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    llm = StubLLMClient(
        json.dumps(
            {
                "answer": "The retrieved details do not specify bathrooms [1].",
                "citations": [1],
            }
        )
    )
    monkeypatch.setattr(chain, "llm_client", llm)

    result = generate_answer(
        "How many bathrooms?",
        retrieved_properties,
    )

    assert "do not specify bathrooms" in result["answer"]
    assert result["citation_indices"] == [1]
    assert "[1]" in result["answer"]


def test_llm_rate_limit_is_surfaced(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    monkeypatch.setattr(
        chain,
        "llm_client",
        StubLLMClient(LLMRateLimitError("rate limited")),
    )

    with pytest.raises(LLMRateLimitError):
        generate_answer("What is the rental price?", retrieved_properties)


def test_fabricated_source_position_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    llm = StubLLMClient(
        json.dumps(
            {
                "answer": "The property has a rental price of 2500 [2].",
                "citations": [2],
            }
        )
    )
    monkeypatch.setattr(chain, "llm_client", llm)

    with pytest.raises(InvalidLLMResponseError, match="not supplied"):
        generate_answer("What is the price?", retrieved_properties)


def test_fabricated_property_id_is_rejected(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    llm = StubLLMClient(
        json.dumps(
            {
                "answer": "Property P-999 is available [1].",
                "citations": [1],
            }
        )
    )
    monkeypatch.setattr(chain, "llm_client", llm)
    monkeypatch.setattr(
        chain,
        "retrieve_properties",
        lambda **kwargs: retrieved_properties,
    )

    result = answer_question("Is P-999 available?", "dataset-1")

    assert result["status"] == "invalid_citations"
    assert result["answer"] == INVALID_CITATIONS_ANSWER


def test_context_limit_is_enforced(
    monkeypatch: pytest.MonkeyPatch,
    retrieved_properties: list[dict[str, Any]],
) -> None:
    monkeypatch.setattr(chain.settings, "llm_max_context_chars", 10)

    with pytest.raises(PromptContextError):
        generate_answer("What is the rental price?", retrieved_properties)
