"""Persistent ChromaDB operations for property documents."""

from __future__ import annotations

import logging
import math
import threading
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from numbers import Real
from pathlib import Path
from typing import Any

from app.core.config import settings

logger = logging.getLogger(__name__)


class VectorStoreError(RuntimeError):
    """Raised when a persistent vector store operation fails."""


class CollectionNotFoundError(VectorStoreError):
    """Raised when an operation targets a collection that does not exist."""


@dataclass(frozen=True)
class VectorDocument:
    """A property document, its source metadata, and its generated vector."""

    id: str
    document: str
    embedding: Sequence[float]
    metadata: Mapping[str, str | int | float | bool]


class PersistentChromaStore:
    """Lazily managed persistent Chroma client using one shared collection."""

    def __init__(self, persist_directory: Path | None = None) -> None:
        self._configured_directory = persist_directory
        self._client: Any | None = None
        self._client_directory: Path | None = None
        self._client_lock = threading.Lock()

    @property
    def persist_directory(self) -> Path:
        directory = self._configured_directory or settings.chroma_persist_directory
        return directory.expanduser().resolve()

    @property
    def collection_name(self) -> str:
        return settings.chroma_collection_name

    def _get_client(self) -> Any:
        directory = self.persist_directory
        if self._client is not None and self._client_directory == directory:
            return self._client

        with self._client_lock:
            if self._client is not None and self._client_directory == directory:
                return self._client
            try:
                import chromadb

                directory.mkdir(parents=True, exist_ok=True)
                self._client = chromadb.PersistentClient(path=str(directory))
                self._client_directory = directory
                logger.info("Initialized persistent ChromaDB at %s.", directory)
            except Exception as error:
                logger.exception("Unable to initialize ChromaDB at %s.", directory)
                raise VectorStoreError(
                    f"Unable to initialize ChromaDB at '{directory}'."
                ) from error
            return self._client

    def create_collection(self) -> Any:
        """Create or return the shared property collection."""
        try:
            return self._get_client().get_or_create_collection(
                name=self.collection_name,
                metadata={"hnsw:space": "cosine"},
            )
        except Exception as error:
            logger.exception(
                "Unable to create ChromaDB collection '%s'.",
                self.collection_name,
            )
            raise VectorStoreError(
                f"Unable to create ChromaDB collection '{self.collection_name}'."
            ) from error

    def _get_collection(self) -> Any:
        try:
            client = self._get_client()
            collections = client.list_collections()
            collection_names = {
                item.name if hasattr(item, "name") else str(item)
                for item in collections
            }
            if self.collection_name not in collection_names:
                raise CollectionNotFoundError(
                    f"ChromaDB collection '{self.collection_name}' does not exist."
                )
            return client.get_collection(name=self.collection_name)
        except CollectionNotFoundError:
            raise
        except Exception as error:
            logger.exception(
                "Unable to access ChromaDB collection '%s'.",
                self.collection_name,
            )
            raise VectorStoreError(
                f"Unable to access ChromaDB collection '{self.collection_name}'."
            ) from error

    @staticmethod
    def _where_arguments(where: Mapping[str, Any] | None) -> dict[str, Any]:
        if where is None:
            return {}
        if not isinstance(where, Mapping) or not where:
            raise ValueError("A non-empty metadata filter is required.")
        return {"where": dict(where)}

    @staticmethod
    def _validate_documents(
        documents: Sequence[VectorDocument],
    ) -> list[VectorDocument]:
        if isinstance(documents, (str, bytes)):
            raise TypeError("Documents must be a sequence of VectorDocument objects.")

        validated = list(documents)
        seen_ids: set[str] = set()
        dimensions: set[int] = set()

        for item in validated:
            if not isinstance(item, VectorDocument):
                raise TypeError("Every item must be a VectorDocument.")
            if not item.id.strip():
                raise ValueError("Document IDs cannot be empty.")
            if item.id in seen_ids:
                raise ValueError(f"Duplicate document ID in input: '{item.id}'.")
            seen_ids.add(item.id)
            if not item.document.strip():
                raise ValueError(f"Document '{item.id}' has empty text.")

            dataset_id = item.metadata.get("dataset_id")
            property_id = item.metadata.get("property_id")
            if not isinstance(dataset_id, str) or not dataset_id.strip():
                raise ValueError(
                    f"Document '{item.id}' requires a non-empty dataset_id."
                )
            if not isinstance(property_id, str) or not property_id.strip():
                raise ValueError(
                    f"Document '{item.id}' requires a non-empty property_id."
                )
            if item.id != f"{dataset_id}:{property_id}":
                raise ValueError(
                    f"Document ID '{item.id}' must be '{dataset_id}:{property_id}'."
                )

            for key, value in item.metadata.items():
                if not isinstance(key, str) or not key:
                    raise ValueError("Metadata keys must be non-empty strings.")
                if not isinstance(value, (str, int, float, bool)):
                    raise TypeError(
                        f"Metadata value for '{key}' must be a ChromaDB scalar."
                    )
                if isinstance(value, float) and not math.isfinite(value):
                    raise ValueError(
                        f"Metadata value for '{key}' must be finite."
                    )

            if isinstance(item.embedding, (str, bytes)) or not item.embedding:
                raise ValueError(f"Document '{item.id}' has an empty embedding.")
            dimensions.add(len(item.embedding))
            for value in item.embedding:
                if isinstance(value, bool) or not isinstance(value, Real):
                    raise TypeError(
                        f"Embedding for '{item.id}' must contain numeric values."
                    )
                if not math.isfinite(float(value)):
                    raise ValueError(
                        f"Embedding for '{item.id}' contains a non-finite value."
                    )

        if len(dimensions) > 1:
            raise ValueError("All embeddings in a batch must have the same dimension.")
        return validated

    @staticmethod
    def _batches(
        documents: Sequence[VectorDocument],
        batch_size: int | None,
    ) -> Sequence[Sequence[VectorDocument]]:
        resolved_size = settings.chroma_batch_size if batch_size is None else batch_size
        if isinstance(resolved_size, bool) or not isinstance(resolved_size, int):
            raise TypeError("ChromaDB batch size must be an integer.")
        if resolved_size <= 0:
            raise ValueError("ChromaDB batch size must be greater than zero.")
        return [
            documents[start : start + resolved_size]
            for start in range(0, len(documents), resolved_size)
        ]

    @staticmethod
    def _collection_payload(
        documents: Sequence[VectorDocument],
    ) -> dict[str, list[Any]]:
        return {
            "ids": [item.id for item in documents],
            "documents": [item.document for item in documents],
            "embeddings": [
                [float(value) for value in item.embedding] for item in documents
            ],
            "metadatas": [dict(item.metadata) for item in documents],
        }

    def add_documents(
        self,
        documents: Sequence[VectorDocument],
        batch_size: int | None = None,
    ) -> int:
        """Add only new IDs; repeated inserts leave existing records unchanged."""
        validated = self._validate_documents(documents)
        if not validated:
            return 0
        collection = self.create_collection()
        added_count = 0
        try:
            for batch in self._batches(validated, batch_size):
                existing = set(
                    collection.get(
                        ids=[item.id for item in batch],
                        include=["metadatas"],
                    )["ids"]
                )
                new_documents = [item for item in batch if item.id not in existing]
                if new_documents:
                    collection.add(**self._collection_payload(new_documents))
                    added_count += len(new_documents)
        except Exception as error:
            logger.exception("Unable to add property documents to ChromaDB.")
            raise VectorStoreError("Unable to add property documents.") from error
        return added_count

    def upsert_documents(
        self,
        documents: Sequence[VectorDocument],
        batch_size: int | None = None,
    ) -> int:
        """Insert or replace documents by their stable dataset-scoped IDs."""
        validated = self._validate_documents(documents)
        if not validated:
            return 0
        collection = self.create_collection()
        upserted_count = 0
        try:
            for batch in self._batches(validated, batch_size):
                collection.upsert(**self._collection_payload(batch))
                upserted_count += len(batch)
        except Exception as error:
            logger.exception("Unable to upsert property documents in ChromaDB.")
            raise VectorStoreError("Unable to upsert property documents.") from error
        return upserted_count

    def get_document(self, document_id: str, dataset_id: str) -> dict[str, Any] | None:
        """Retrieve a document only when it belongs to the requested dataset."""
        collection = self._get_collection()
        try:
            result = collection.get(
                ids=[document_id],
                where={"dataset_id": dataset_id},
                include=["documents", "metadatas", "embeddings"],
            )
        except Exception as error:
            logger.exception("Unable to retrieve ChromaDB document '%s'.", document_id)
            raise VectorStoreError(
                f"Unable to retrieve document '{document_id}'."
            ) from error
        if not result["ids"]:
            return None

        embedding = result["embeddings"][0]
        if hasattr(embedding, "tolist"):
            embedding = embedding.tolist()
        return {
            "id": result["ids"][0],
            "document": result["documents"][0],
            "metadata": result["metadatas"][0],
            "embedding": [float(value) for value in embedding],
        }

    def delete_document(self, document_id: str, dataset_id: str) -> bool:
        """Delete a document only if it matches the supplied dataset."""
        collection = self._get_collection()
        try:
            existing = collection.get(
                ids=[document_id],
                where={"dataset_id": dataset_id},
                include=["metadatas"],
            )["ids"]
            if not existing:
                return False
            collection.delete(ids=existing)
            return True
        except Exception as error:
            logger.exception("Unable to delete ChromaDB document '%s'.", document_id)
            raise VectorStoreError(
                f"Unable to delete document '{document_id}'."
            ) from error

    def delete_dataset(self, dataset_id: str) -> int:
        """Delete and count all records belonging to one dataset."""
        collection = self._get_collection()
        try:
            ids = collection.get(
                where={"dataset_id": dataset_id},
                include=["metadatas"],
            )["ids"]
            if ids:
                collection.delete(ids=ids)
            return len(ids)
        except Exception as error:
            logger.exception("Unable to delete ChromaDB dataset '%s'.", dataset_id)
            raise VectorStoreError(
                f"Unable to delete dataset '{dataset_id}'."
            ) from error

    def get_collection_stats(self, dataset_id: str | None = None) -> dict[str, Any]:
        """Return the total collection count, optionally filtered by dataset."""
        collection = self._get_collection()
        try:
            if dataset_id is None:
                count = collection.count()
            else:
                count = len(
                    collection.get(
                        where={"dataset_id": dataset_id},
                        include=["metadatas"],
                    )["ids"]
                )
            return {
                "collection_name": self.collection_name,
                "document_count": count,
                "dataset_id": dataset_id,
                "persist_directory": str(self.persist_directory),
            }
        except Exception as error:
            logger.exception("Unable to get ChromaDB collection statistics.")
            raise VectorStoreError(
                "Unable to get ChromaDB collection statistics."
            ) from error

    def has_documents(self, where: Mapping[str, Any] | None = None) -> bool:
        """Check whether the collection or a metadata-filtered subset has records."""
        collection = self._get_collection()
        try:
            if where is None:
                return collection.count() > 0
            return bool(
                collection.get(
                    **self._where_arguments(where),
                    limit=1,
                    include=["metadatas"],
                )["ids"]
            )
        except Exception as error:
            logger.exception("Unable to check for matching ChromaDB documents.")
            raise VectorStoreError(
                "Unable to check for matching property documents."
            ) from error

    def query_documents(
        self,
        query_embedding: Sequence[float],
        where: Mapping[str, Any] | None,
        n_results: int,
    ) -> dict[str, Any]:
        """Run vector similarity search across the collection or a filtered subset."""
        if isinstance(query_embedding, (str, bytes)) or not query_embedding:
            raise ValueError("Query embedding cannot be empty.")
        if isinstance(n_results, bool) or not isinstance(n_results, int):
            raise TypeError("The number of results must be an integer.")
        if n_results <= 0:
            raise ValueError("The number of results must be greater than zero.")
        where_arguments = self._where_arguments(where)

        vector: list[float] = []
        for value in query_embedding:
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError("Query embedding must contain numeric values.")
            converted = float(value)
            if not math.isfinite(converted):
                raise ValueError("Query embedding must contain finite values.")
            vector.append(converted)

        collection = self._get_collection()
        try:
            return collection.query(
                query_embeddings=[vector],
                **where_arguments,
                n_results=n_results,
                include=["documents", "metadatas", "distances"],
            )
        except Exception as error:
            logger.exception("Unable to query ChromaDB property documents.")
            raise VectorStoreError("Unable to query property documents.") from error

    def get_documents(
        self,
        where: Mapping[str, Any] | None,
        limit: int,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return a paginated set of records from the collection or a filter."""
        where_arguments = self._where_arguments(where)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("Limit must be a positive integer.")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("Offset must be a non-negative integer.")

        collection = self._get_collection()
        try:
            result = collection.get(
                **where_arguments,
                limit=limit,
                offset=offset,
                include=["documents", "metadatas"],
            )
        except Exception as error:
            logger.exception("Unable to list ChromaDB property documents.")
            raise VectorStoreError("Unable to list property documents.") from error
        return [
            {
                "document_id": document_id,
                "document": document,
                "metadata": metadata,
            }
            for document_id, document, metadata in zip(
                result["ids"],
                result["documents"],
                result["metadatas"],
                strict=True,
            )
        ]

    def get_document_metadata(
        self,
        where: Mapping[str, Any] | None,
        limit: int,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Return metadata without document text, optionally filtered."""
        where_arguments = self._where_arguments(where)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit <= 0:
            raise ValueError("Limit must be a positive integer.")
        if isinstance(offset, bool) or not isinstance(offset, int) or offset < 0:
            raise ValueError("Offset must be a non-negative integer.")

        collection = self._get_collection()
        try:
            metadata = collection.get(
                **where_arguments,
                limit=limit,
                offset=offset,
                include=["metadatas"],
            )["metadatas"]
        except Exception as error:
            logger.exception("Unable to list ChromaDB property metadata.")
            raise VectorStoreError("Unable to list property metadata.") from error
        if not isinstance(metadata, list) or not all(
            isinstance(item, dict) for item in metadata
        ):
            raise VectorStoreError("Property metadata response is invalid.")
        return metadata

    def count_documents(self, where: Mapping[str, Any] | None = None) -> int:
        """Count the collection or records matching metadata filters."""
        collection = self._get_collection()
        try:
            if where is None:
                return collection.count()
            return len(
                collection.get(
                    **self._where_arguments(where),
                    include=["metadatas"],
                )["ids"]
            )
        except Exception as error:
            logger.exception("Unable to count ChromaDB property documents.")
            raise VectorStoreError("Unable to count property documents.") from error


_default_store = PersistentChromaStore()


def create_collection() -> Any:
    """Create or return the configured persistent property collection."""
    return _default_store.create_collection()


def add_documents(
    documents: Sequence[VectorDocument],
    batch_size: int | None = None,
) -> int:
    """Add new property documents to the configured collection."""
    return _default_store.add_documents(documents, batch_size)


def upsert_documents(
    documents: Sequence[VectorDocument],
    batch_size: int | None = None,
) -> int:
    """Upsert property documents to the configured collection."""
    return _default_store.upsert_documents(documents, batch_size)


def get_document(document_id: str, dataset_id: str) -> dict[str, Any] | None:
    """Retrieve a dataset-scoped property document."""
    return _default_store.get_document(document_id, dataset_id)


def delete_document(document_id: str, dataset_id: str) -> bool:
    """Delete a dataset-scoped property document."""
    return _default_store.delete_document(document_id, dataset_id)


def delete_dataset(dataset_id: str) -> int:
    """Delete all property documents for one dataset."""
    return _default_store.delete_dataset(dataset_id)


def get_collection_stats(dataset_id: str | None = None) -> dict[str, Any]:
    """Get document counts for the collection or one dataset."""
    return _default_store.get_collection_stats(dataset_id)


def query_documents(
    query_embedding: Sequence[float],
    where: Mapping[str, Any] | None,
    n_results: int,
) -> dict[str, Any]:
    """Run similarity search in the configured collection."""
    return _default_store.query_documents(query_embedding, where, n_results)


def get_documents(
    where: Mapping[str, Any] | None,
    limit: int,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Get paginated property documents from the configured collection."""
    return _default_store.get_documents(where, limit, offset)


def get_document_metadata(
    where: Mapping[str, Any] | None,
    limit: int,
    offset: int = 0,
) -> list[dict[str, Any]]:
    """Get paginated property metadata from the configured collection."""
    return _default_store.get_document_metadata(where, limit, offset)


def count_documents(where: Mapping[str, Any] | None = None) -> int:
    """Count matching property documents in the configured collection."""
    return _default_store.count_documents(where)


def has_documents(where: Mapping[str, Any] | None = None) -> bool:
    """Check for documents in the collection or a metadata-filtered subset."""
    return _default_store.has_documents(where)
