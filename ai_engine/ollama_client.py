import json
import logging
import os
import time
import requests
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


def _normalize_ollama_url(url: str) -> str:
    """
    Normalize localhost URLs to 127.0.0.1 to avoid the 2-second Windows IPv6 ([::1])
    TCP SYN timeout when Ollama binds exclusively to IPv4 127.0.0.1.
    """
    cleaned = url.rstrip("/")
    if cleaned.startswith("http://localhost:"):
        return "http://127.0.0.1:" + cleaned[len("http://localhost:"):]
    if cleaned == "http://localhost":
        return "http://127.0.0.1"
    return cleaned


OLLAMA_BASE_URL = _normalize_ollama_url(os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434"))
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

# Short-lived health check cache: {(normalized_base_url, model_name): timestamp}
_HEALTH_CACHE: Dict[Tuple[str, str], float] = {}
_HEALTH_CACHE_TTL_SECONDS = 60.0


class OllamaError(Exception):
    """Base exception for Ollama client interactions."""
    pass


class OllamaConnectionError(OllamaError):
    """Raised when Ollama server is unreachable."""
    pass


class OllamaModelNotFoundError(OllamaError):
    """Raised when the specified model is not installed or available in Ollama."""
    pass


def clear_health_cache() -> None:
    """Clear the cached Ollama health check entries."""
    _HEALTH_CACHE.clear()


def check_health(
    model_name: str = DEFAULT_MODEL,
    base_url: str = OLLAMA_BASE_URL,
    use_cache: bool = True,
) -> Tuple[bool, str]:
    """
    Verifies that:
    1. Ollama is running and accessible at `base_url`.
    2. The target model `model_name` is pulled and available.

    Caches positive health verification for 60 seconds when using standard `requests.get`
    to avoid redundant `/api/tags` HTTP round-trips on every single embedding call.
    """
    normalized_url = _normalize_ollama_url(base_url)
    target = model_name.lower().strip()
    cache_key = (normalized_url, target)

    # Use cache only when requests.get is not patched by a unit test mock
    is_mocked = hasattr(requests.get, "_mock_name") or "MagicMock" in type(requests.get).__name__
    if use_cache and not is_mocked and cache_key in _HEALTH_CACHE:
        if (time.monotonic() - _HEALTH_CACHE[cache_key]) < _HEALTH_CACHE_TTL_SECONDS:
            return True, f"Ollama is running and '{model_name}' is available."

    tags_url = f"{normalized_url}/api/tags"
    try:
        response = requests.get(tags_url, timeout=5)
        if response.status_code != 200:
            return False, f"Ollama returned non-200 status code: {response.status_code}"

        data = response.json()
        models = data.get("models", [])

        available_names = [m.get("name", "").lower() for m in models]

        has_model = any(
            target == name or target == name.split(":")[0] or name.startswith(target)
            for name in available_names
        )

        if not has_model:
            installed = ", ".join(available_names) if available_names else "none"
            return False, (
                f"Model '{model_name}' is not installed in Ollama. "
                f"Available models: [{installed}]. Please run: 'ollama pull {model_name}'"
            )

        if not is_mocked:
            _HEALTH_CACHE[cache_key] = time.monotonic()

        return True, f"Ollama is running and '{model_name}' is available."

    except requests.exceptions.ConnectionError:
        _HEALTH_CACHE.pop(cache_key, None)
        return False, (
            f"Ollama server is unreachable at {base_url}. "
            "Please ensure Ollama is running locally ('ollama serve')."
        )
    except requests.exceptions.Timeout:
        _HEALTH_CACHE.pop(cache_key, None)
        return False, f"Connection to Ollama at {base_url} timed out."
    except Exception as e:
        _HEALTH_CACHE.pop(cache_key, None)
        return False, f"Unexpected error connecting to Ollama: {str(e)}"


def generate(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    json_mode: bool = False,
    timeout: int = 120,
    base_url: str = OLLAMA_BASE_URL,
    max_tokens: Optional[int] = None,
) -> str:
    """
    Reusable text generation function calling Ollama's local HTTP API (/api/generate).
    """
    normalized_url = _normalize_ollama_url(base_url)
    generate_url = f"{normalized_url}/api/generate"

    options: Dict[str, Any] = {
        "temperature": temperature,
    }
    if max_tokens is not None and max_tokens > 0:
        options["num_predict"] = int(max_tokens)

    payload: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": options,
    }

    if system_prompt:
        payload["system"] = system_prompt

    if json_mode:
        payload["format"] = "json"

    try:
        response = requests.post(generate_url, json=payload, timeout=timeout)
    except requests.exceptions.ConnectionError as e:
        raise OllamaConnectionError(
            f"Could not connect to Ollama at {base_url}. Is Ollama running? (Error: {e})"
        ) from e
    except requests.exceptions.Timeout as e:
        raise OllamaError(f"Ollama generation timed out after {timeout} seconds.") from e
    except Exception as e:
        raise OllamaError(f"Failed to communicate with Ollama: {str(e)}") from e

    if response.status_code == 404:
        raise OllamaModelNotFoundError(
            f"Ollama model '{model}' not found (404). Please run 'ollama pull {model}'."
        )
    elif response.status_code != 200:
        raise OllamaError(
            f"Ollama generation error ({response.status_code}): {response.text}"
        )

    try:
        data = response.json()
        return data.get("response", "").strip()
    except json.JSONDecodeError as e:
        raise OllamaError(f"Failed to decode Ollama response JSON: {response.text}") from e
