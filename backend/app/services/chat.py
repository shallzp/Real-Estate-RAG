"""Chat query service coordinating retrieval and answer generation."""

from __future__ import annotations

from typing import Any
from uuid import UUID

from app.core.config import settings
from app.rag.chain import answer_question


def query_chat(
    *,
    question: str,
    dataset_id: UUID,
    top_k: int | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Delegate chat queries to the existing RAG pipeline."""
    return answer_question(
        question=question,
        dataset_id=str(dataset_id),
        top_k=(
            settings.retrieval_default_top_k
            if top_k is None
            else top_k
        ),
        filters=filters,
    )
