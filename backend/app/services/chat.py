"""Chat query service coordinating retrieval and answer generation."""

from __future__ import annotations

from typing import Any

from app.core.config import settings
from app.rag.chain import answer_question


def query_chat(
    *,
    question: str,
    top_k: int | None = None,
    filters: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Search all indexed datasets and answer using retrieved records."""
    return answer_question(
        question=question,
        top_k=(
            settings.retrieval_default_top_k
            if top_k is None
            else top_k
        ),
        filters=filters,
    )
