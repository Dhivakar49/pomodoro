"""
Persistent ChromaDB vector store module for FocusAI.
Manages document chunk indexing, metadata storage, similarity search,
re-indexing without duplicates, and document deletion.
"""

import logging
import os
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import chromadb

from .chunker import ChunkingError, chunk_text
from .embedder import EmbeddingError, embed_text, embed_texts
from .ollama_client import OllamaError

logger = logging.getLogger(__name__)

BASE_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CHROMA_DIR = str(BASE_DIR / "chroma_db")
DEFAULT_COLLECTION_NAME = os.getenv("CHROMA_COLLECTION_NAME", "focusai_documents")

# Cache PersistentClient instances by resolved directory path
_CLIENT_CACHE: Dict[str, Any] = {}


class VectorStoreError(Exception):
    """Raised when a ChromaDB initialization, indexing, query, or deletion operation fails."""
    pass


def get_persist_directory(persist_directory: Optional[str] = None) -> str:
    """
    Resolve the ChromaDB persistent storage directory.
    Uses `persist_directory` if explicitly provided, otherwise checks the
    `CHROMA_DB_DIR` environment variable, falling back to `<BASE_DIR>/chroma_db`.
    Automatically creates the directory if it does not exist.
    """
    target_dir = persist_directory if persist_directory is not None else os.getenv("CHROMA_DB_DIR", DEFAULT_CHROMA_DIR)
    if not target_dir or not str(target_dir).strip():
        raise VectorStoreError("ChromaDB storage directory path cannot be empty.")

    resolved_path = os.path.abspath(str(target_dir).strip())
    try:
        os.makedirs(resolved_path, exist_ok=True)
    except OSError as e:
        raise VectorStoreError(f"Failed to create or access ChromaDB directory '{resolved_path}': {e}") from e

    return resolved_path


def clear_client_cache() -> None:
    """Clear cached ChromaDB PersistentClient instances."""
    _CLIENT_CACHE.clear()


def get_chroma_client(persist_directory: Optional[str] = None):
    """
    Initialize or retrieve a persistent ChromaDB client for the given directory.
    Always uses `chromadb.PersistentClient` (never in-memory).
    """
    resolved_dir = get_persist_directory(persist_directory)
    if resolved_dir not in _CLIENT_CACHE:
        try:
            _CLIENT_CACHE[resolved_dir] = chromadb.PersistentClient(path=resolved_dir)
        except Exception as e:
            raise VectorStoreError(
                f"Failed to initialize ChromaDB PersistentClient at '{resolved_dir}': {e}"
            ) from e
    return _CLIENT_CACHE[resolved_dir]


def get_collection(
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
):
    """
    Initialize or retrieve the persistent ChromaDB collection.

    Args:
        collection_name: Name of the ChromaDB collection (default: 'focusai_documents').
        persist_directory: Optional custom directory path for persistent storage.

    Returns:
        ChromaDB Collection instance.

    Raises:
        VectorStoreError: If collection name is invalid or ChromaDB fails to open it.
    """
    if not collection_name or not str(collection_name).strip():
        raise VectorStoreError("Collection name cannot be empty.")

    client = get_chroma_client(persist_directory=persist_directory)
    try:
        return client.get_or_create_collection(
            name=str(collection_name).strip(),
            metadata={"hnsw:space": "cosine"},
        )
    except Exception as e:
        raise VectorStoreError(
            f"Failed to get or create ChromaDB collection '{collection_name}': {e}"
        ) from e


def index_document(
    document_id: Union[int, str],
    text: str,
    filename: str = "untitled",
    chunk_size: int = 1000,
    overlap: int = 150,
    extra_metadata: Optional[Dict[str, Union[str, int, float, bool]]] = None,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Chunk, embed, and store a document in the persistent ChromaDB vector store.
    Re-indexing the same `document_id` replaces its previous chunks cleanly without duplicates.

    Args:
        document_id: Stable document identifier (e.g., Django Document model primary key).
        text: Extracted raw or cleaned text of the document.
        filename: Original document filename.
        chunk_size: Target character size per chunk (default: 1000).
        overlap: Character overlap between consecutive chunks (default: 150).
        extra_metadata: Optional dictionary of primitive metadata fields to attach to each chunk.
        collection_name: Target ChromaDB collection name.
        persist_directory: Optional custom storage path.

    Returns:
        Dictionary summarizing the indexing operation:
        {
            "document_id": str,
            "filename": str,
            "chunks_indexed": int,
            "chunk_ids": List[str]
        }

    Raises:
        VectorStoreError: On invalid document_id, chunking failure, embedding failure, or storage failure.
    """
    if document_id is None or not str(document_id).strip():
        raise VectorStoreError("document_id is required to index a document.")

    doc_id_str = str(document_id).strip()
    clean_filename = str(filename).strip() if filename and str(filename).strip() else "untitled"

    # Handle empty or whitespace-only text gracefully
    if not text or not str(text).strip():
        # Ensure collection directory is initialized even on empty doc
        get_collection(collection_name=collection_name, persist_directory=persist_directory)
        return {
            "document_id": doc_id_str,
            "filename": clean_filename,
            "chunks_indexed": 0,
            "chunk_ids": [],
        }

    # 1. Split document into chunks using Phase 3A chunker
    try:
        chunks = chunk_text(text, chunk_size=chunk_size, overlap=overlap)
    except ChunkingError as e:
        raise VectorStoreError(f"Chunking error for document '{doc_id_str}': {e}") from e

    if not chunks:
        return {
            "document_id": doc_id_str,
            "filename": clean_filename,
            "chunks_indexed": 0,
            "chunk_ids": [],
        }

    # 2. Generate embeddings for all chunks using Phase 3B embedder
    try:
        embeddings = embed_texts(chunks)
    except (EmbeddingError, OllamaError) as e:
        raise VectorStoreError(f"Embedding generation failed for document '{doc_id_str}': {e}") from e
    except Exception as e:
        raise VectorStoreError(f"Unexpected error generating embeddings for document '{doc_id_str}': {e}") from e

    if not embeddings or len(embeddings) != len(chunks) or any(not vec for vec in embeddings):
        raise VectorStoreError(
            f"Invalid embeddings returned for document '{doc_id_str}': "
            f"expected {len(chunks)} non-empty vectors."
        )

    # 3. Prepare chunk IDs and metadata
    chunk_ids: List[str] = []
    metadatas: List[Dict[str, Union[str, int, float, bool]]] = []

    for idx in range(len(chunks)):
        chunk_id = f"doc_{doc_id_str}_chunk_{idx}"
        chunk_ids.append(chunk_id)

        meta: Dict[str, Union[str, int, float, bool]] = {
            "document_id": doc_id_str,
            "filename": clean_filename,
            "chunk_index": idx,
        }
        if extra_metadata and isinstance(extra_metadata, dict):
            for k, v in extra_metadata.items():
                if k not in ("document_id", "filename", "chunk_index") and isinstance(v, (str, int, float, bool)):
                    meta[k] = v
        metadatas.append(meta)

    # 4. Store in ChromaDB collection (remove any previous chunks for this document_id first
    # so re-indexing a shorter version never leaves stale trailing chunks behind)
    collection = get_collection(collection_name=collection_name, persist_directory=persist_directory)
    try:
        existing = collection.get(where={"document_id": doc_id_str}, include=[])
        existing_ids = existing.get("ids", []) if existing else []
        if existing_ids:
            collection.delete(ids=existing_ids)

        collection.upsert(
            ids=chunk_ids,
            documents=chunks,
            embeddings=embeddings,
            metadatas=metadatas,
        )
    except Exception as e:
        raise VectorStoreError(f"Failed to store chunks in ChromaDB for document '{doc_id_str}': {e}") from e

    return {
        "document_id": doc_id_str,
        "filename": clean_filename,
        "chunks_indexed": len(chunks),
        "chunk_ids": chunk_ids,
    }


# Alias for convenience
add_document = index_document


def query_similar_chunks(
    query_text: str,
    top_k: int = 5,
    document_id: Optional[Union[int, str]] = None,
    where: Optional[Dict[str, Any]] = None,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
    query_embedding: Optional[List[float]] = None,
) -> List[Dict[str, Any]]:
    """
    Embed a search query and retrieve the top-k most semantically similar chunks from ChromaDB.

    Args:
        query_text: The natural language question or query string.
        top_k: Maximum number of matching chunks to return (default: 5).
        document_id: Optional single document ID filter.
        where: Optional custom ChromaDB metadata filter dictionary.
        collection_name: Target ChromaDB collection name.
        persist_directory: Optional custom storage path.

    Returns:
        List of matching chunk dictionaries ordered by relevance:
        [
            {
                "chunk_id": str,
                "text": str,
                "document_id": str,
                "filename": str,
                "chunk_index": int,
                "distance": float,
                "metadata": dict
            },
            ...
        ]

    Raises:
        VectorStoreError: If top_k is invalid, query embedding fails, or ChromaDB query fails.
    """
    if not isinstance(top_k, int) or top_k <= 0:
        raise VectorStoreError(f"top_k must be a positive integer, got {top_k}")

    if not query_text or not str(query_text).strip():
        return []

    collection = get_collection(collection_name=collection_name, persist_directory=persist_directory)

    try:
        total_chunks = collection.count()
    except Exception as e:
        raise VectorStoreError(f"Failed to count chunks in ChromaDB collection: {e}") from e

    if total_chunks == 0:
        return []

    # Generate embedding for query text if not pre-computed
    if query_embedding is None:
        try:
            query_embedding = embed_text(str(query_text).strip())
        except (EmbeddingError, OllamaError) as e:
            raise VectorStoreError(f"Failed to embed query text: {e}") from e
        except Exception as e:
            raise VectorStoreError(f"Unexpected error embedding query text: {e}") from e

    if not query_embedding:
        return []

    # Build optional metadata filter
    where_filter: Optional[Dict[str, Any]] = None
    if document_id is not None and str(document_id).strip():
        where_filter = {"document_id": str(document_id).strip()}
        if where and isinstance(where, dict):
            where_filter = {"$and": [where_filter, where]}
    elif where and isinstance(where, dict):
        where_filter = where

    # Query ChromaDB directly (ChromaDB 1.5+ automatically clamps results to matching candidate count)
    try:
        n_results = min(top_k, total_chunks)
        raw_results = collection.query(
            query_embeddings=[query_embedding],
            n_results=n_results,
            where=where_filter,
            include=["documents", "metadatas", "distances"],
        )
    except Exception as e:
        raise VectorStoreError(f"ChromaDB similarity query failed: {e}") from e

    ids_list = (raw_results.get("ids") or [[]])[0]
    docs_list = (raw_results.get("documents") or [[]])[0]
    metas_list = (raw_results.get("metadatas") or [[]])[0]
    dists_list = (raw_results.get("distances") or [[]])[0]

    results: List[Dict[str, Any]] = []
    for idx, chunk_id in enumerate(ids_list):
        doc_text = docs_list[idx] if idx < len(docs_list) else ""
        meta = metas_list[idx] if idx < len(metas_list) and metas_list[idx] else {}
        distance = dists_list[idx] if idx < len(dists_list) else 0.0

        results.append({
            "chunk_id": chunk_id,
            "text": doc_text,
            "document_id": meta.get("document_id", ""),
            "filename": meta.get("filename", ""),
            "chunk_index": meta.get("chunk_index", 0),
            "distance": float(distance) if distance is not None else 0.0,
            "metadata": meta,
        })

    return results


def delete_document_chunks(
    document_id: Union[int, str],
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
) -> int:
    """
    Delete all stored chunks and embeddings associated with a given `document_id`.

    Args:
        document_id: Identifier of the document whose chunks should be removed.
        collection_name: Target ChromaDB collection name.
        persist_directory: Optional custom storage path.

    Returns:
        Number of chunks deleted (0 if no chunks existed for the document).

    Raises:
        VectorStoreError: If document_id is invalid or deletion fails.
    """
    if document_id is None or not str(document_id).strip():
        raise VectorStoreError("document_id is required to delete document chunks.")

    doc_id_str = str(document_id).strip()
    collection = get_collection(collection_name=collection_name, persist_directory=persist_directory)

    try:
        existing = collection.get(where={"document_id": doc_id_str}, include=[])
        existing_ids = existing.get("ids", []) if existing else []
        if not existing_ids:
            return 0

        collection.delete(ids=existing_ids)
        return len(existing_ids)
    except Exception as e:
        raise VectorStoreError(f"Failed to delete chunks for document '{doc_id_str}': {e}") from e


def get_collection_stats(
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Return statistics about the persistent ChromaDB vector collection.

    Returns:
        {
            "collection_name": str,
            "persist_directory": str,
            "total_chunks": int,
            "total_documents": int,
            "document_ids": List[str]
        }
    """
    resolved_dir = get_persist_directory(persist_directory)
    collection = get_collection(collection_name=collection_name, persist_directory=resolved_dir)

    try:
        total_chunks = collection.count()
        unique_docs = set()
        if total_chunks > 0:
            records = collection.get(include=["metadatas"])
            for meta in records.get("metadatas") or []:
                if meta and "document_id" in meta:
                    unique_docs.add(str(meta["document_id"]))

        return {
            "collection_name": collection.name,
            "persist_directory": resolved_dir,
            "total_chunks": total_chunks,
            "total_documents": len(unique_docs),
            "document_ids": sorted(list(unique_docs)),
        }
    except Exception as e:
        raise VectorStoreError(f"Failed to retrieve collection statistics: {e}") from e
