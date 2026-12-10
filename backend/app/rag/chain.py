"""RAG orchestration and validated answer generation."""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Mapping, Sequence
from typing import Any

from app.core.config import settings
from app.llm.client import InvalidLLMResponseError, llm_client
from app.rag.prompt import PromptContextError, build_messages
from app.rag.response_formatter import (
    INSUFFICIENT_INFORMATION_ANSWER,
    format_rag_response,
)
from app.retrieval.retriever import retrieve_properties

logger = logging.getLogger(__name__)

_CITATION_PATTERN = re.compile(r"\[(\d+)\]")
_BRACKETED_TEXT_PATTERN = re.compile(r"\[([^\]]+)\]")


def _validate_question(question: str) -> None:
    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be a non-empty string.")


def _parse_answer(
    response_text: str,
    included_documents: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    try:
        response = json.loads(response_text)
    except (json.JSONDecodeError, TypeError) as error:
        raise InvalidLLMResponseError(
            "The LLM response was not valid JSON."
        ) from error
    if not isinstance(response, dict) or set(response) != {"answer", "citations"}:
        raise InvalidLLMResponseError(
            "The LLM response must contain only answer and citations fields."
        )

    answer = response["answer"]
    citations = response["citations"]
    if not isinstance(answer, str) or not answer.strip():
        raise InvalidLLMResponseError("The LLM response contained no answer text.")
    if not isinstance(citations, list):
        raise InvalidLLMResponseError("The LLM citations field must be a list.")

    citation_numbers: list[int] = []
    for citation in citations:
        if isinstance(citation, bool) or not isinstance(citation, int):
            raise InvalidLLMResponseError(
                "LLM citations must be numeric source positions."
            )
        if citation < 1 or citation > len(included_documents):
            raise InvalidLLMResponseError(
                "The LLM cited a source that was not supplied."
            )
        if citation in citation_numbers:
            raise InvalidLLMResponseError("The LLM returned duplicate citations.")
        citation_numbers.append(citation)

    markers = {int(value) for value in _CITATION_PATTERN.findall(answer)}
    if markers != set(citation_numbers):
        raise InvalidLLMResponseError(
            "Answer citation markers must match the citations array."
        )
    bracketed_text = _BRACKETED_TEXT_PATTERN.findall(answer)
    if any(not value.isdigit() for value in bracketed_text):
        raise InvalidLLMResponseError(
            "The LLM must use numeric source positions instead of generated IDs."
        )
    return {
        "answer": answer.strip(),
        "citation_indices": citation_numbers,
    }


def generate_answer(
    question: str,
    retrieved_documents: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    """Generate an answer grounded in the supplied records only.

    The LLM supplies numeric source positions, which are checked and mapped to
    numeric source positions for the response formatter to validate and map to
    property IDs. It cannot provide source records.
    """
    _validate_question(question)
    if isinstance(retrieved_documents, (str, bytes)):
        raise ValueError("Retrieved documents must be a sequence of records.")
    documents = list(retrieved_documents)
    if not documents:
        return {
            "answer": INSUFFICIENT_INFORMATION_ANSWER,
            "citation_indices": [],
        }

    messages, included_documents = build_messages(
        question,
        documents,
        settings.llm_max_context_chars,
    )
    response_text = llm_client.complete(messages)
    try:
        return _parse_answer(response_text, included_documents)
    except InvalidLLMResponseError:
        logger.warning("The LLM returned an invalid or unsupported answer.")
        raise
    except (KeyError, TypeError) as error:
        raise InvalidLLMResponseError(
            "The LLM response could not be mapped to retrieved properties."
        ) from error


def answer_question(
    question: str,
    dataset_id: str,
    top_k: int = settings.retrieval_default_top_k,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Retrieve records and generate an answer with separate source records."""
    _validate_question(question)
    retrieved_documents = retrieve_properties(
        query=question,
        dataset_id=dataset_id,
        top_k=top_k,
        filters=filters,
    )
    if not retrieved_documents:
        return format_rag_response("", [])

    try:
        generated = generate_answer(question, retrieved_documents)
    except PromptContextError:
        logger.warning("Retrieved records could not be safely added to RAG context.")
        return format_rag_response("", retrieved_documents)
    return format_rag_response(
        generated["answer"],
        retrieved_documents,
        generated["citation_indices"],
    )
