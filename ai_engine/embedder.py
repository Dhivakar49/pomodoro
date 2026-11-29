"""
Local embedding generator module for FocusAI using Ollama.
Converts text chunks into dense numerical vector embeddings for retrieval-augmented generation (RAG).
"""

import json
import logging
import os
import requests
from typing import List, Union

from .ollama_client import (
    OLLAMA_BASE_URL,
    OllamaConnectionError,
    OllamaError,
    OllamaModelNotFoundError,
    _normalize_ollama_url,
    check_health,
)

logger = logging.getLogger(__name__)

DEFAULT_EMBED_MODEL = os.getenv("OLLAMA_EMBED_MODEL", "nomic-embed-text")


class EmbeddingError(OllamaError):
    """Raised when an error occurs during text embedding generation."""
    pass


def _validate_vector(vector: List[Union[float, int]], context_msg: str = "") -> None:
    """Validate that the embedding is a non-empty list of numerical values."""
    if not isinstance(vector, list) or len(vector) == 0:
        raise EmbeddingError(f"Embedding response returned an empty vector. {context_msg}")
    if not all(isinstance(val, (int, float)) for val in vector):
        raise EmbeddingError(f"Embedding vector contains non-numerical values. {context_msg}")


def embed_text(
    text: str,
    model: str = DEFAULT_EMBED_MODEL,
    base_url: str = OLLAMA_BASE_URL,
    timeout: int = 60,
) -> List[float]:
    """
    Generates a dense numerical vector embedding for a single text string using Ollama.

    Args:
        text: Input text string to embed.
        model: Ollama embedding model (default: nomic-embed-text).
        base_url: Ollama API base URL.
        timeout: HTTP request timeout in seconds.

    Returns:
        List of floating point numbers representing the embedding vector.
        Returns an empty list `[]` if input text is empty or whitespace-only.

    Raises:
        OllamaConnectionError: If Ollama server is unreachable.
        OllamaModelNotFoundError: If the embedding model is missing on the server.
        EmbeddingError: If Ollama responds with an error or invalid vector structure.
    """
    if not text or not text.strip():
        return []

    cleaned_text = text.strip()
    results = embed_texts([cleaned_text], model=model, base_url=base_url, timeout=timeout)
    return results[0] if results else []


def embed_texts(
    texts: List[str],
    model: str = DEFAULT_EMBED_MODEL,
    base_url: str = OLLAMA_BASE_URL,
    timeout: int = 120,
) -> List[List[float]]:
    """
    Generates dense vector embeddings for a list of text strings using Ollama's /api/embed endpoint.

    Args:
        texts: List of input text strings to embed.
        model: Ollama embedding model (default: nomic-embed-text).
        base_url: Ollama API base URL.
        timeout: HTTP request timeout in seconds.

    Returns:
        List of embedding vectors, matching the number and order of input texts.
        Whitespace-only or empty strings result in an empty list `[]` at their respective index.

    Raises:
        OllamaConnectionError: If Ollama server is unreachable.
        OllamaModelNotFoundError: If the embedding model is missing on the server.
        EmbeddingError: If Ollama responds with an error or invalid vector structure.
    """
    if not texts:
        return []

    # Filter non-empty texts to send to Ollama while tracking original indices
    valid_indices = []
    valid_inputs = []
    for idx, t in enumerate(texts):
        if t and t.strip():
            valid_indices.append(idx)
            valid_inputs.append(t.strip())

    # Pre-allocate result list with empty lists
    output_embeddings: List[List[float]] = [[] for _ in texts]

    if not valid_inputs:
        return output_embeddings

    # Check model health and availability
    healthy, status_msg = check_health(model_name=model, base_url=base_url)
    if not healthy:
        if "not installed" in status_msg or "Available models" in status_msg:
            raise OllamaModelNotFoundError(status_msg)
        if "unreachable" in status_msg or "timed out" in status_msg:
            raise OllamaConnectionError(status_msg)
        raise EmbeddingError(status_msg)

    # Primary Ollama embedding endpoint (/api/embed)
    normalized_url = _normalize_ollama_url(base_url)
    embed_url = f"{normalized_url}/api/embed"
    payload = {
        "model": model,
        "input": valid_inputs,
    }

    try:
        response = requests.post(embed_url, json=payload, timeout=timeout)
    except requests.exceptions.ConnectionError as e:
        raise OllamaConnectionError(
            f"Could not connect to Ollama at {base_url}. Please ensure Ollama is running ('ollama serve')."
        ) from e
    except requests.exceptions.Timeout as e:
        raise EmbeddingError(f"Embedding request to Ollama timed out after {timeout} seconds.") from e
    except Exception as e:
        raise EmbeddingError(f"Unexpected error communicating with Ollama: {str(e)}") from e

    # Handle fallback for older Ollama versions that only support /api/embeddings (single input)
    if response.status_code == 404:
        logger.info(f"/api/embed not found (404), falling back to legacy /api/embeddings")
        legacy_embeddings = []
        for inp in valid_inputs:
            legacy_url = f"{base_url}/api/embeddings"
            try:
                leg_resp = requests.post(
                    legacy_url,
                    json={"model": model, "prompt": inp},
                    timeout=timeout,
                )
                if leg_resp.status_code == 404:
                    raise OllamaModelNotFoundError(
                        f"Model '{model}' not found in Ollama. Run: 'ollama pull {model}'"
                    )
                if leg_resp.status_code != 200:
                    raise EmbeddingError(f"Legacy embedding error ({leg_resp.status_code}): {leg_resp.text}")
                data = leg_resp.json()
                vec = data.get("embedding", [])
                _validate_vector(vec, context_msg="From /api/embeddings.")
                legacy_embeddings.append(vec)
            except requests.exceptions.ConnectionError as e:
                raise OllamaConnectionError(f"Ollama disconnected during embedding: {e}") from e

        for orig_idx, vec in zip(valid_indices, legacy_embeddings):
            output_embeddings[orig_idx] = vec
        return output_embeddings

    if response.status_code == 400:
        err_msg = response.text
        if "model" in err_msg.lower() and "not found" in err_msg.lower():
            raise OllamaModelNotFoundError(
                f"Model '{model}' not found in Ollama. Please run 'ollama pull {model}'."
            )
        raise EmbeddingError(f"Ollama rejected embedding request (400): {err_msg}")

    if response.status_code != 200:
        raise EmbeddingError(f"Ollama returned HTTP error {response.status_code}: {response.text}")

    try:
        data = response.json()
    except json.JSONDecodeError as e:
        raise EmbeddingError(f"Failed to parse Ollama JSON response: {response.text}") from e

    embeddings = data.get("embeddings")
    if not isinstance(embeddings, list):
        raise EmbeddingError(f"Malformed Ollama response: expected 'embeddings' list, got {type(embeddings)}")

    if len(embeddings) != len(valid_inputs):
        raise EmbeddingError(
            f"Embedding count mismatch: sent {len(valid_inputs)} inputs, received {len(embeddings)} embeddings."
        )

    for i, vec in enumerate(embeddings):
        _validate_vector(vec, context_msg=f"Item {i} in batch.")

    for orig_idx, vec in zip(valid_indices, embeddings):
        output_embeddings[orig_idx] = vec

    return output_embeddings
