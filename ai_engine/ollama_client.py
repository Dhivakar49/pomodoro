import json
import logging
import os
import requests
from typing import Any, Dict, List, Optional, Tuple

logger = logging.getLogger(__name__)

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434").rstrip("/")
DEFAULT_MODEL = os.getenv("OLLAMA_MODEL", "llama3.2:3b")

class OllamaError(Exception):
    """Base exception for Ollama client interactions."""
    pass

class OllamaConnectionError(OllamaError):
    """Raised when Ollama server is unreachable."""
    pass

class OllamaModelNotFoundError(OllamaError):
    """Raised when the specified model is not installed or available in Ollama."""
    pass

def check_health(model_name: str = DEFAULT_MODEL, base_url: str = OLLAMA_BASE_URL) -> Tuple[bool, str]:
    """
    Verifies that:
    1. Ollama is running and accessible at `base_url`.
    2. The target model `model_name` is pulled and available.

    Returns:
        (is_healthy: bool, status_message: str)
    """
    tags_url = f"{base_url}/api/tags"
    try:
        response = requests.get(tags_url, timeout=5)
        if response.status_code != 200:
            return False, f"Ollama returned non-200 status code: {response.status_code}"
        
        data = response.json()
        models = data.get("models", [])
        
        # Check model availability by matching full name, name without tag, or prefix
        target = model_name.lower().strip()
        available_names = [m.get("name", "").lower() for m in models]
        
        # Exact match or match before colon (e.g., 'llama3.2:3b' vs 'llama3.2:3b' or 'llama3.2')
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
            
        return True, f"Ollama is running and '{model_name}' is available."

    except requests.exceptions.ConnectionError:
        return False, (
            f"Ollama server is unreachable at {base_url}. "
            "Please ensure Ollama is running locally ('ollama serve')."
        )
    except requests.exceptions.Timeout:
        return False, f"Connection to Ollama at {base_url} timed out."
    except Exception as e:
        return False, f"Unexpected error connecting to Ollama: {str(e)}"

def generate(
    prompt: str,
    system_prompt: Optional[str] = None,
    model: str = DEFAULT_MODEL,
    temperature: float = 0.3,
    json_mode: bool = False,
    timeout: int = 120,
    base_url: str = OLLAMA_BASE_URL,
) -> str:
    """
    Reusable text generation function calling Ollama's local HTTP API (/api/generate).
    
    Args:
        prompt: The user prompt / input text.
        system_prompt: Optional system instruction.
        model: Ollama model name (default: llama3.2:3b).
        temperature: Sampling temperature (lower = more deterministic).
        json_mode: If True, instructs Ollama to enforce valid JSON format output.
        timeout: HTTP request timeout in seconds.
        base_url: Ollama base URL.

    Returns:
        Generated text response string.

    Raises:
        OllamaConnectionError: If Ollama cannot be reached.
        OllamaModelNotFoundError: If the model is not found on the server.
        OllamaError: If the server returns an error.
    """
    generate_url = f"{base_url}/api/generate"
    
    payload: Dict[str, Any] = {
        "model": model,
        "prompt": prompt,
        "stream": False,
        "options": {
            "temperature": temperature,
        }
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

