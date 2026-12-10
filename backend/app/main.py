"""FastAPI application entry point."""

import logging
from collections.abc import Awaitable, Callable
from contextlib import asynccontextmanager
from time import perf_counter
from typing import AsyncIterator

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse, Response

from app.api.v1.router import api_router
from app.core.config import settings
from app.core.logging import configure_logging
from app.embeddings.model import EmbeddingError
from app.llm.client import (
    InvalidLLMResponseError,
    LLMConfigurationError,
    LLMError,
    LLMProviderError,
    LLMRateLimitError,
    LLMTimeoutError,
)
from app.retrieval.filters import FilterValidationError
from app.retrieval.retriever import DatasetNotFoundError as RetrievalDatasetNotFoundError
from app.retrieval.retriever import RetrievalInputError
from app.services.datasets import (
    DatasetNotFoundError,
    DatasetStorageError,
)
from app.services.properties import AmbiguousPropertyError, PropertyNotFoundError
from app.vectorstore.chroma_client import CollectionNotFoundError, VectorStoreError

configure_logging(settings.log_level)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Log application startup and shutdown."""
    logger.info(
        "Starting %s in %s mode",
        settings.app_name,
        settings.environment,
    )
    yield
    logger.info("Shutting down %s", settings.app_name)


app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=[str(settings.frontend_url).rstrip("/")],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix=settings.api_v1_prefix)


def _error_response(status_code: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content={"detail": {"code": code, "message": message}},
    )


@app.exception_handler(RequestValidationError)
async def request_validation_error(
    _: Request,
    error: RequestValidationError,
) -> JSONResponse:
    details = [
        {
            "location": list(item["loc"]),
            "message": item["msg"],
            "type": item["type"],
        }
        for item in error.errors()
    ]
    return JSONResponse(
        status_code=422,
        content={
            "detail": {
                "code": "validation_error",
                "message": "Request validation failed.",
                "errors": jsonable_encoder(details),
            }
        },
    )


@app.exception_handler(StarletteHTTPException)
async def http_exception(
    _: Request,
    error: StarletteHTTPException,
) -> JSONResponse:
    return _error_response(error.status_code, "http_error", str(error.detail))


@app.exception_handler(DatasetNotFoundError)
@app.exception_handler(RetrievalDatasetNotFoundError)
@app.exception_handler(PropertyNotFoundError)
async def not_found_error(_: Request, error: Exception) -> JSONResponse:
    return _error_response(404, "not_found", str(error))


@app.exception_handler(AmbiguousPropertyError)
async def ambiguous_property_error(
    _: Request,
    error: AmbiguousPropertyError,
) -> JSONResponse:
    return _error_response(409, "ambiguous_property", str(error))


@app.exception_handler(FilterValidationError)
@app.exception_handler(RetrievalInputError)
async def invalid_retrieval_request(_: Request, error: ValueError) -> JSONResponse:
    return _error_response(422, "invalid_request", str(error))


@app.exception_handler(CollectionNotFoundError)
async def collection_not_found(_: Request, error: CollectionNotFoundError) -> JSONResponse:
    return _error_response(404, "collection_not_found", str(error))


@app.exception_handler(DatasetStorageError)
async def dataset_storage_error(
    _: Request,
    error: DatasetStorageError,
) -> JSONResponse:
    logger.exception("Dataset storage operation failed.")
    return _error_response(500, "dataset_storage_error", str(error))


@app.exception_handler(EmbeddingError)
@app.exception_handler(VectorStoreError)
async def storage_dependency_error(_: Request, error: Exception) -> JSONResponse:
    logger.exception("A backend storage or embedding dependency failed.")
    return _error_response(
        503,
        "backend_unavailable",
        "A required backend storage or embedding dependency is unavailable.",
    )


@app.exception_handler(LLMRateLimitError)
async def llm_rate_limit_error(
    _: Request,
    error: LLMRateLimitError,
) -> JSONResponse:
    return _error_response(429, "llm_rate_limited", str(error))


@app.exception_handler(LLMTimeoutError)
async def llm_timeout_error(_: Request, error: LLMTimeoutError) -> JSONResponse:
    return _error_response(504, "llm_timeout", str(error))


@app.exception_handler(LLMConfigurationError)
async def llm_configuration_error(
    _: Request,
    error: LLMConfigurationError,
) -> JSONResponse:
    return _error_response(503, "llm_unavailable", str(error))


@app.exception_handler(InvalidLLMResponseError)
@app.exception_handler(LLMProviderError)
@app.exception_handler(LLMError)
async def llm_provider_error(_: Request, error: LLMError) -> JSONResponse:
    logger.exception("LLM request could not be completed.")
    return _error_response(502, "llm_failure", str(error))


@app.middleware("http")
async def log_api_requests(
    request: Request,
    call_next: Callable[[Request], Awaitable[Response]],
) -> Response:
    """Log request outcomes and unexpected application errors."""
    started_at = perf_counter()
    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (perf_counter() - started_at) * 1000
        logger.exception(
            "Request failed method=%s path=%s duration_ms=%.2f",
            request.method,
            request.url.path,
            duration_ms,
        )
        raise

    duration_ms = (perf_counter() - started_at) * 1000
    log_level = logging.INFO
    if response.status_code >= 500:
        log_level = logging.ERROR
    elif response.status_code >= 400:
        log_level = logging.WARNING

    logger.log(
        log_level,
        "Request completed method=%s path=%s status_code=%d duration_ms=%.2f",
        request.method,
        request.url.path,
        response.status_code,
        duration_ms,
    )
    return response
