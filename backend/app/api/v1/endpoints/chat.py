"""Chat query endpoint."""

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from app.schemas.chat import ChatQueryRequest, ChatQueryResponse
from app.services.chat import query_chat

router = APIRouter(prefix="/chat", tags=["chat"])


@router.post(
    "/query",
    response_model=ChatQueryResponse,
    responses={
        404: {"description": "Dataset not found"},
        422: {"description": "Invalid question or metadata filters"},
        429: {"description": "LLM provider rate limit"},
        502: {"description": "LLM provider failure"},
        503: {"description": "LLM or vector store unavailable"},
        504: {"description": "LLM request timed out"},
    },
)
async def create_chat_answer(request: ChatQueryRequest) -> ChatQueryResponse:
    """Retrieve property records and return a cited answer."""
    result = await run_in_threadpool(
        query_chat,
        question=request.question,
        dataset_id=request.dataset_id,
        top_k=request.top_k,
        filters=request.filters,
    )
    return ChatQueryResponse.model_validate(result)
