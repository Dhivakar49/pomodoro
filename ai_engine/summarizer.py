import logging
from .ollama_client import generate, OllamaError, check_health
from .prompts import SUMMARY_SYSTEM_PROMPT, SUMMARY_USER_PROMPT

logger = logging.getLogger(__name__)

def summarize(text: str, max_chars: int = 12000) -> str:
    """
    Generate a comprehensive, structured study summary using local Ollama (llama3.2:3b).
    
    Args:
        text: Extracted text from the student's document.
        max_chars: Maximum characters to send to the LLM (llama3.2:3b has a 128k context window).
        
    Returns:
        Clean summary text with headings and bullet points.
    """
    if not text or not text.strip():
        return "No text content available to summarize."

    # Validate Ollama and model availability first
    healthy, status_msg = check_health()
    if not healthy:
        return f"Ollama Summary Unavailable: {status_msg}"

    truncated_text = text[:max_chars].strip()
    prompt = SUMMARY_USER_PROMPT.format(document_text=truncated_text)

    try:
        summary_result = generate(
            prompt=prompt,
            system_prompt=SUMMARY_SYSTEM_PROMPT,
            temperature=0.2,  # Low temperature for factual fidelity
            timeout=180
        )
        return summary_result if summary_result else "Summary generation returned empty response."
    except OllamaError as e:
        logger.error(f"Ollama summarization error: {e}")
        return f"Summary Error: {str(e)}"
    except Exception as e:
        logger.error(f"Unexpected summarization error: {e}")
        return f"Unexpected error during summarization: {str(e)}"
