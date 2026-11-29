import json
import logging
import re
from typing import Any, Dict, List, Union
from .ollama_client import generate, OllamaError, check_health
from .prompts import QUIZ_SYSTEM_PROMPT, QUIZ_USER_PROMPT

logger = logging.getLogger(__name__)

def _clean_and_parse_json(raw_output: str) -> List[Dict[str, Any]]:
    """
    Safely extract and parse JSON questions from model output.
    Handles:
    - Raw JSON array: `[{...}]`
    - JSON object with list key: `{"questions": [...]}` or `{"quiz": [...]}`
    - Single JSON question object: `{"question": "...", "options": [...]}`
    - Markdown fenced code blocks: ````json ... ````
    """
    text = raw_output.strip()
    
    # Strip markdown code blocks if present
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
        text = text.strip()

    try:
        parsed = json.loads(text)
        if isinstance(parsed, list):
            return parsed
        if isinstance(parsed, dict):
            # If wrapped in a known key
            for key in ("questions", "quiz", "mcqs", "data", "items"):
                if key in parsed and isinstance(parsed[key], list):
                    return parsed[key]
            # If the model returned a single question object directly
            if "question" in parsed and "options" in parsed:
                return [parsed]
    except json.JSONDecodeError:
        pass

    # Regex extraction fallback: look for the first JSON array [ ... ]
    array_match = re.search(r"\[\s*\{.*\}\s*\]", text, re.DOTALL)
    if array_match:
        try:
            parsed = json.loads(array_match.group(0))
            if isinstance(parsed, list):
                return parsed
        except json.JSONDecodeError:
            pass

    # Regex extraction fallback: look for first JSON object { ... }
    obj_match = re.search(r"\{.*\}", text, re.DOTALL)
    if obj_match:
        try:
            parsed = json.loads(obj_match.group(0))
            if isinstance(parsed, dict):
                for key in ("questions", "quiz", "mcqs", "data", "items"):
                    if key in parsed and isinstance(parsed[key], list):
                        return parsed[key]
                if "question" in parsed and "options" in parsed:
                    return [parsed]
        except json.JSONDecodeError:
            pass

    return []

def _normalize_quiz_data(raw_questions: List[Any]) -> List[Dict[str, Any]]:
    """
    Validates and normalizes questions to match the required schema:
    [
      {
        "question": "Question text",
        "options": ["A", "B", "C", "D"],
        "correct": 0
      }
    ]
    """
    valid_questions = []

    for item in raw_questions:
        if not isinstance(item, dict):
            continue

        q_text = item.get("question") or item.get("question_text") or item.get("prompt")
        options = item.get("options") or item.get("choices")
        correct_val = item.get("correct") if "correct" in item else item.get("answer")

        if not q_text or not isinstance(q_text, str) or not options or not isinstance(options, list):
            continue

        clean_options = [str(opt).strip() for opt in options if str(opt).strip()]
        if len(clean_options) < 2:
            continue
            
        if len(clean_options) > 4:
            clean_options = clean_options[:4]

        # Resolve correct index (zero-based integer)
        correct_idx = 0
        if isinstance(correct_val, int):
            if 0 <= correct_val < len(clean_options):
                correct_idx = correct_val
            else:
                correct_idx = 0
        elif isinstance(correct_val, str):
            correct_val_str = correct_val.strip()
            letter_map = {"a": 0, "b": 1, "c": 2, "d": 3}
            lower_clean = correct_val_str.lower().rstrip(".)")
            if lower_clean in letter_map and letter_map[lower_clean] < len(clean_options):
                correct_idx = letter_map[lower_clean]
            elif correct_val_str.isdigit() and 0 <= int(correct_val_str) < len(clean_options):
                correct_idx = int(correct_val_str)
            else:
                found = False
                for idx, opt in enumerate(clean_options):
                    if opt.lower() == correct_val_str.lower():
                        correct_idx = idx
                        found = True
                        break
                if not found:
                    correct_idx = 0

        valid_questions.append({
            "question": str(q_text).strip(),
            "options": clean_options,
            "correct": correct_idx
        })

    return valid_questions

def generate_quiz(text: str, num_questions: int = 5, max_chars: int = 12000) -> Union[List[Dict[str, Any]], str]:
    """
    Generate multiple choice questions using local Ollama (llama3.2:3b).
    
    Returns:
        List of dicts formatted as:
        [{"question": "...", "options": ["..."], "correct": 0}]
        Or fallback message string if Ollama is unavailable.
    """
    if not text or not text.strip():
        return "No text available to generate quiz questions."

    healthy, status_msg = check_health()
    if not healthy:
        logger.warning(f"Ollama health check failed: {status_msg}")
        return f"Ollama Quiz Generation Unavailable: {status_msg}"

    truncated_text = text[:max_chars].strip()
    prompt = QUIZ_USER_PROMPT.format(
        num_questions=num_questions,
        document_text=truncated_text
    )

    try:
        raw_output = generate(
            prompt=prompt,
            system_prompt=QUIZ_SYSTEM_PROMPT,
            temperature=0.3,
            json_mode=True,
            timeout=180
        )
        
        parsed = _clean_and_parse_json(raw_output)
        normalized = _normalize_quiz_data(parsed)
        
        if normalized:
            return normalized
            
        logger.warning(f"Could not parse valid quiz questions from model output: {raw_output[:200]}")
        return "Could not parse quiz questions from the AI model output. Please try again."

    except OllamaError as e:
        logger.error(f"Ollama quiz generation error: {e}")
        return f"Quiz Generation Error: {str(e)}"
    except Exception as e:
        logger.error(f"Unexpected quiz generation error: {e}")
        return f"Unexpected error during quiz generation: {str(e)}"
