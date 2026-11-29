"""
Retrieval-Augmented Generation (RAG) question-answering service for FocusAI.
Retrieves relevant document chunks from ChromaDB with strict user/session ownership
isolation, multi-turn conversation contextualization, relevance threshold filtering,
and grounded answer generation using local Ollama (llama3.2:3b).
"""

import logging
import os
import re
import time
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from documents.models import Document

from .embedder import EmbeddingError, embed_text
from .ollama_client import DEFAULT_MODEL, OllamaError, generate
from .prompts import (
    CONTEXTUALIZE_QUESTION_SYSTEM_PROMPT,
    CONTEXTUALIZE_QUESTION_USER_PROMPT,
    RAG_SYSTEM_PROMPT,
    RAG_USER_PROMPT,
)
from .vector_store import (
    DEFAULT_COLLECTION_NAME,
    VectorStoreError,
    query_similar_chunks,
)

logger = logging.getLogger(__name__)

DEFAULT_TOP_K = 5
MAX_QUESTION_LENGTH = 1000
MAX_HISTORY_MESSAGES = 6
MAX_HISTORY_MESSAGE_LENGTH = 1500
ALLOWED_HISTORY_ROLES = {"user", "assistant"}

# ChromaDB uses cosine distance (d = 1 - cosine_similarity) on focusai_documents.
DEFAULT_MAX_DISTANCE = float(os.getenv("RAG_MAX_DISTANCE", "0.48"))
DEFAULT_MIN_SIMILARITY: Optional[float] = (
    float(os.getenv("RAG_MIN_SIMILARITY"))
    if os.getenv("RAG_MIN_SIMILARITY") is not None
    else None
)

NO_RELEVANT_CHUNKS_MESSAGE = (
    "I could not find the answer to your question in your uploaded study notes. "
    "Please make sure the relevant document has been uploaded and indexed."
)

_NO_ANSWER_PATTERNS = (
    r"could not find the answer to your question in (?:your |the )?uploaded (?:study )?notes",
    r"cannot find the answer (?:to your question )?in (?:your |the )?uploaded (?:study )?notes",
    r"the answer (?:is not|could not be) found in (?:your |the )?uploaded (?:study )?notes",
    r"the uploaded (?:study )?notes do not contain (?:any )?information (?:about|on|regarding)",
    r"not specified in (?:your |the )?uploaded (?:study )?notes",
)

_FOLLOW_UP_PRONOUN_PATTERN = re.compile(
    r"\b(it|its|they|them|their|theirs|this|that|these|those|one|ones|former|latter|previous|above|same|other|another)\b",
    re.IGNORECASE,
)

_FOLLOW_UP_INTENT_PATTERN = re.compile(
    r"\b(example|examples|instance|simplify|simple|simply|elaborate|explain|more|detail|details|"
    r"advantage|advantages|disadvantage|disadvantages|benefit|benefits|limitation|limitations|"
    r"difference|different|differ|compare|comparison|versus|vs|reduce|prevent|avoid|fix|solve|"
    r"step|steps|stage|stages|type|types|kind|kinds|category|categories|metric|metrics|"
    r"formula|equation|purpose|role|apply|application|applications)\b",
    re.IGNORECASE,
)

_FOLLOW_UP_PREFIX_PATTERN = re.compile(
    r"^(why|how|when|where|and\b|also\b|what about|how about|can you|could you|give\b|list\b|name\b|show\b|tell\b)",
    re.IGNORECASE,
)


class RAGServiceError(Exception):
    """Base exception for all RAG question-answering service errors."""
    pass


class InvalidQuestionError(RAGServiceError, ValueError):
    """Raised when a user question is empty, whitespace-only, or exceeds maximum length."""
    pass


class InvalidConversationHistoryError(InvalidQuestionError):
    """Raised when conversation history is malformed or contains invalid roles."""
    pass


class UnauthorizedDocumentAccessError(RAGServiceError, PermissionError):
    """Raised when a user or session attempts to query documents without authorization."""
    pass


class RAGEmbeddingError(RAGServiceError):
    """Raised when generating the query embedding fails."""
    pass


class RAGRetrievalError(RAGServiceError):
    """Raised when retrieving chunks from ChromaDB fails."""
    pass


class RAGGenerationError(RAGServiceError):
    """Raised when generating the answer via Ollama fails."""
    pass


def validate_question(question: Any, max_length: int = MAX_QUESTION_LENGTH) -> str:
    """
    Validate and normalize a student's question.

    Raises:
        InvalidQuestionError: If question is not a string, is empty/whitespace, or exceeds `max_length`.
    """
    if not isinstance(question, str):
        raise InvalidQuestionError("Question must be a text string.")

    cleaned = question.strip()
    if not cleaned:
        raise InvalidQuestionError("Question cannot be empty or whitespace-only.")

    if len(cleaned) > max_length:
        raise InvalidQuestionError(
            f"Question length ({len(cleaned)} characters) exceeds the maximum allowed length of {max_length} characters."
        )

    return cleaned


def _sanitize_excerpt_for_prompt(text: str) -> str:
    """
    Neutralize XML/structural tags inside untrusted document text or conversation history
    so embedded prompt-injection strings cannot break out of prompt delimiters.
    """
    if not text:
        return ""
    reserved_tags = (
        r"</?retrieved_context>",
        r"</?document_excerpt>",
        r"</?student_question>",
        r"</?conversation_history>",
        r"</?interpreted_question>",
        r"</?follow_up_question>",
        r"</?system>",
    )
    sanitized = text
    for pattern in reserved_tags:
        sanitized = re.sub(pattern, "[escaped_tag]", sanitized, flags=re.IGNORECASE)
    return sanitized.strip()


def validate_conversation_history(
    history: Any,
    max_messages: int = MAX_HISTORY_MESSAGES,
    max_message_length: int = MAX_HISTORY_MESSAGE_LENGTH,
) -> List[Dict[str, str]]:
    """
    Validate, sanitize, and truncate client-supplied conversation history.

    Rules:
    - Accepts `None` (treated as `[]`) or a `list` of message objects.
    - Each message must be a `dict` with `"role"` in `{"user", "assistant"}` and `"content"` as `str`.
    - Rejects `"system"` or any other role with `InvalidConversationHistoryError`.
    - Truncates oversized message content to `max_message_length` characters and sanitizes delimiter tags.
    - Retains only the most recent `max_messages` (default: 6) non-empty messages.
    """
    if history is None:
        return []

    if not isinstance(history, list):
        raise InvalidConversationHistoryError("Conversation history must be a list of message objects.")

    validated: List[Dict[str, str]] = []
    for idx, item in enumerate(history):
        if not isinstance(item, dict):
            raise InvalidConversationHistoryError(
                f"Invalid history item at index {idx}: each entry must be a JSON object."
            )

        role = item.get("role")
        if not isinstance(role, str) or role not in ALLOWED_HISTORY_ROLES:
            raise InvalidConversationHistoryError(
                f"Invalid role '{role}' in conversation history: only 'user' and 'assistant' roles are allowed."
            )

        content = item.get("content")
        if not isinstance(content, str):
            raise InvalidConversationHistoryError(
                f"Invalid content at history index {idx}: message content must be a string."
            )

        # Truncate oversized content safely and neutralize structural prompt tags
        truncated_content = content[:max_message_length]
        sanitized_content = _sanitize_excerpt_for_prompt(truncated_content)
        if sanitized_content:
            validated.append({
                "role": role,
                "content": sanitized_content,
            })

    if max_messages > 0 and len(validated) > max_messages:
        validated = validated[-max_messages:]

    return validated


def _is_follow_up_question(question: str) -> bool:
    """
    Determine whether a question likely contains conversational references or elliptical
    follow-up phrasing that benefits from history contextualization.
    Standalone questions introducing a completely new topic (e.g., 'What is quantum entanglement?',
    'What is overfitting?', 'Define clustering.') without pronouns or follow-up markers return False.
    """
    cleaned = question.strip()
    # Self-contained 'What is/are <topic>?' or 'Define <topic>' without pronouns or follow-up markers
    if re.match(r"^(?:what\s+(?:is|are)|define)\s+[a-z0-9_-]+(?:\s+[a-z0-9_-]+)*[.?]?$", cleaned, re.IGNORECASE):
        if not _FOLLOW_UP_PRONOUN_PATTERN.search(cleaned) and not _FOLLOW_UP_INTENT_PATTERN.search(cleaned):
            return False

    if len(cleaned.split()) <= 4:
        return True

    if _FOLLOW_UP_PRONOUN_PATTERN.search(cleaned):
        return True
    if _FOLLOW_UP_INTENT_PATTERN.search(cleaned):
        return True
    if _FOLLOW_UP_PREFIX_PATTERN.search(cleaned):
        return True

    return False


def contextualize_question(
    question: str,
    history: List[Dict[str, str]],
    model: str = DEFAULT_MODEL,
) -> str:
    """
    Convert a follow-up question into a standalone retrieval query using recent conversation history
    and the local Ollama model (`llama3.2:3b`).
    Falls back safely to the original `question` if history is empty, the question is already standalone,
    or the LLM call fails.
    """
    if not history:
        return question

    if not _is_follow_up_question(question):
        return question

    history_lines: List[str] = []
    for msg in history[-MAX_HISTORY_MESSAGES:]:
        role_label = "User" if msg["role"] == "user" else "Assistant"
        history_lines.append(f"{role_label}: {msg['content']}")
    history_text = "\n".join(history_lines)

    user_prompt = CONTEXTUALIZE_QUESTION_USER_PROMPT.format(
        history_text=history_text,
        question=question,
    )

    try:
        rewritten = generate(
            prompt=user_prompt,
            system_prompt=CONTEXTUALIZE_QUESTION_SYSTEM_PROMPT,
            model=model,
            temperature=0.0,
        )
        if not rewritten or not rewritten.strip():
            return question

        # Take first non-empty line and strip surrounding quotes or prefixes
        first_line = rewritten.strip().splitlines()[0].strip()
        first_line = re.sub(
            r"^(?:standalone\s+(?:search\s+)?(?:question|query)\s*:\s*)",
            "",
            first_line,
            flags=re.IGNORECASE,
        ).strip()
        first_line = first_line.strip("\"'`").strip()

        if not first_line or len(first_line) > MAX_QUESTION_LENGTH:
            return question

        return first_line
    except Exception as e:
        logger.warning("Contextualization failed, falling back to original question: %s", e)
        return question


def _authorize_and_resolve_scope(
    document_id: Optional[Union[int, str]] = None,
    user: Any = None,
    session_key: Optional[str] = None,
) -> Tuple[str, Set[str], Set[str], Optional[str]]:
    """
    Enforce relational-database ownership and resolve the caller's authorized scope.
    """
    is_authenticated_user = user is not None and getattr(user, "is_authenticated", False)
    clean_session = str(session_key).strip() if session_key is not None else ""

    if is_authenticated_user:
        owner_tag = f"user_{user.pk}"
        owned_qs = Document.objects.filter(user=user)
        forbidden_qs = Document.objects.exclude(user=user)
    elif clean_session:
        owner_tag = f"session_{clean_session}"
        owned_qs = Document.objects.filter(user__isnull=True, session_key=clean_session)
        forbidden_qs = Document.objects.exclude(user__isnull=True, session_key=clean_session)
    else:
        raise UnauthorizedDocumentAccessError(
            "Authentication or a valid session key is required to query uploaded documents."
        )

    owned_doc_ids: Set[str] = {str(pk) for pk in owned_qs.values_list("id", flat=True)}
    forbidden_doc_ids: Set[str] = {str(pk) for pk in forbidden_qs.values_list("id", flat=True)}

    if document_id is not None:
        doc_id_str = str(document_id).strip()
        if not doc_id_str:
            raise UnauthorizedDocumentAccessError("Invalid document_id specified.")

        if doc_id_str not in owned_doc_ids:
            raise UnauthorizedDocumentAccessError(
                f"Access denied: document '{doc_id_str}' does not exist or does not belong to the current user/session."
            )
        return owner_tag, {doc_id_str}, forbidden_doc_ids, doc_id_str

    return owner_tag, owned_doc_ids, forbidden_doc_ids, None


def _is_no_answer_response(answer_text: str) -> bool:
    """
    Detect whether the generated LLM response indicates that the answer could not
    be found anywhere in the retrieved excerpts.
    """
    if not answer_text or not answer_text.strip():
        return True
    normalized = answer_text.strip()
    if normalized == NO_RELEVANT_CHUNKS_MESSAGE:
        return True
    for pattern in _NO_ANSWER_PATTERNS[:4]:
        if re.search(pattern, normalized, flags=re.IGNORECASE):
            return True
    return False


def _build_no_answer_result(
    question: str,
    target_doc_id: Optional[str],
    contextualized_query: Optional[str] = None,
    timings_ms: Optional[Dict[str, float]] = None,
) -> Dict[str, Any]:
    """Build a consistent grounded no-answer result with empty source lists."""
    res: Dict[str, Any] = {
        "question": question,
        "contextualized_query": contextualized_query or question,
        "answer": NO_RELEVANT_CHUNKS_MESSAGE,
        "has_answer": False,
        "sources": [],
        "retrieved_chunks": [],
        "document_id": target_doc_id,
        "filename": None,
        "chunk_index": None,
        "distance": None,
        "similarity": None,
    }
    if timings_ms is not None:
        res["timings_ms"] = timings_ms
    return res


def _trim_overlapping_chunk_prefix(prev_text: str, curr_text: str, max_overlap_check: int = 250) -> str:
    """
    If `curr_text` begins with an exact substring from the tail of `prev_text` (due to
    sliding-window chunk overlap), trim the redundant overlapping prefix from `curr_text`
    to reduce prompt token prefill latency without losing unique text.
    """
    if not prev_text or not curr_text:
        return curr_text
    if curr_text in prev_text:
        return ""
    if prev_text in curr_text:
        return curr_text

    tail = prev_text[-max_overlap_check:]
    min_match = 25
    for overlap_len in range(min(len(tail), len(curr_text)), min_match - 1, -1):
        candidate = tail[-overlap_len:]
        if curr_text.startswith(candidate):
            trimmed = curr_text[overlap_len:].lstrip()
            return trimmed if trimmed else curr_text
    return curr_text


def build_rag_prompt(
    question: str,
    chunks: List[Dict[str, Any]],
    history: Optional[List[Dict[str, str]]] = None,
    contextualized_query: Optional[str] = None,
) -> Tuple[str, str]:
    """
    Build the `(system_prompt, user_prompt)` pair from retrieved chunks, optional conversation
    history, and the user's original question.
    """
    ordered_chunks = sorted(
        chunks,
        key=lambda c: (str(c.get("document_id", "")), int(c.get("chunk_index", 0))),
    )

    # Filter out chunks whose entire text is already contained inside an adjacent chunk of the same document
    deduped_chunks: List[Dict[str, Any]] = []
    for idx, chunk in enumerate(ordered_chunks):
        c_doc = str(chunk.get("document_id", ""))
        c_text = str(chunk.get("text", "")).strip()
        is_redundant_subset = False
        for j, other in enumerate(ordered_chunks):
            if idx != j and str(other.get("document_id", "")) == c_doc:
                o_text = str(other.get("text", "")).strip()
                if len(c_text) < len(o_text) and c_text in o_text:
                    is_redundant_subset = True
                    break
        if not is_redundant_subset:
            deduped_chunks.append(chunk)

    active_chunks = deduped_chunks if deduped_chunks else ordered_chunks

    formatted_excerpts: List[str] = []
    prev_doc_id: Optional[str] = None
    prev_raw_text: str = ""

    for idx, chunk in enumerate(active_chunks):
        doc_id = str(chunk.get("document_id", "unknown"))
        filename = chunk.get("filename", "untitled")
        chunk_index = chunk.get("chunk_index", 0)
        raw_text = str(chunk.get("text", "")).strip()

        if prev_doc_id == doc_id and prev_raw_text:
            trimmed_text = _trim_overlapping_chunk_prefix(prev_raw_text, raw_text)
        else:
            trimmed_text = raw_text

        prev_doc_id = doc_id
        prev_raw_text = raw_text

        safe_text = _sanitize_excerpt_for_prompt(trimmed_text or raw_text)

        excerpt_block = (
            f"[Source {idx + 1} | Document ID: {doc_id} | Filename: {filename} | Chunk Index: {chunk_index}]\n"
            f"<document_excerpt>\n"
            f"{safe_text}\n"
            f"</document_excerpt>"
        )
        formatted_excerpts.append(excerpt_block)

    context_text = "\n\n".join(formatted_excerpts)

    conversation_blocks: List[str] = []
    if history:
        history_lines = [
            f"{'User' if m['role'] == 'user' else 'Assistant'}: {_sanitize_excerpt_for_prompt(m['content'])}"
            for m in history[-MAX_HISTORY_MESSAGES:]
        ]
        conversation_blocks.append(
            "\n<conversation_history>\n"
            + "\n".join(history_lines)
            + "\n</conversation_history>"
        )

    question_block_text = question
    if contextualized_query and contextualized_query.strip() and contextualized_query.strip() != question.strip():
        safe_interp = _sanitize_excerpt_for_prompt(contextualized_query)
        conversation_blocks.append(
            f"\n<interpreted_question>\n{safe_interp}\n</interpreted_question>"
        )
        question_block_text = f"{question}\n(In conversation context: {safe_interp})"

    conversation_context_block = "\n".join(conversation_blocks) + ("\n" if conversation_blocks else "")

    user_prompt = RAG_USER_PROMPT.format(
        context_text=context_text,
        conversation_context_block=conversation_context_block,
        question=question_block_text,
    )
    return RAG_SYSTEM_PROMPT, user_prompt


def answer_question(
    question: str,
    document_id: Optional[Union[int, str]] = None,
    user: Any = None,
    session_key: Optional[str] = None,
    history: Optional[List[Dict[str, str]]] = None,
    top_k: int = DEFAULT_TOP_K,
    max_distance: Optional[float] = DEFAULT_MAX_DISTANCE,
    min_similarity: Optional[float] = DEFAULT_MIN_SIMILARITY,
    model: str = DEFAULT_MODEL,
    collection_name: str = DEFAULT_COLLECTION_NAME,
    persist_directory: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Answer a student's question using Retrieval-Augmented Generation (RAG) over their owned documents,
    supporting multi-turn follow-up questions via validated conversation history.
    """
    if not isinstance(top_k, int) or top_k <= 0:
        raise RAGServiceError(f"top_k must be a positive integer, got {top_k}")

    t_start = time.perf_counter()

    # 1. Validate question and optional conversation history
    cleaned_question = validate_question(question)
    validated_history = validate_conversation_history(history)

    # 2. Verify authorization and resolve accessible document scope (history cannot bypass ownership)
    owner_tag, owned_doc_ids, forbidden_doc_ids, target_doc_id = _authorize_and_resolve_scope(
        document_id=document_id,
        user=user,
        session_key=session_key,
    )

    # 3. Contextualize follow-up question for retrieval while preserving original question for final answer
    t_ctx_start = time.perf_counter()
    retrieval_query = cleaned_question
    if validated_history:
        retrieval_query = contextualize_question(
            question=cleaned_question,
            history=validated_history,
            model=model,
        )
    contextualization_ms = (time.perf_counter() - t_ctx_start) * 1000.0

    # 4. Generate query embedding using existing embedder
    t_emb_start = time.perf_counter()
    try:
        query_embedding = embed_text(retrieval_query)
    except (EmbeddingError, OllamaError) as e:
        logger.error("RAG query embedding error: %s", e)
        raise RAGEmbeddingError(f"Failed to generate embedding for question: {e}") from e
    except Exception as e:
        logger.error("Unexpected RAG query embedding error: %s", e)
        raise RAGEmbeddingError(f"Unexpected error generating question embedding: {e}") from e
    embedding_ms = (time.perf_counter() - t_emb_start) * 1000.0

    if not query_embedding:
        raise RAGEmbeddingError("Embedding model returned an empty vector for the question.")

    # 5. Build metadata filter for ChromaDB retrieval
    t_ret_start = time.perf_counter()
    where_filter: Dict[str, Any] = {"owner": owner_tag}
    if target_doc_id is None and owned_doc_ids:
        if len(owned_doc_ids) == 1:
            only_doc_id = next(iter(owned_doc_ids))
            where_filter = {"$and": [{"owner": owner_tag}, {"document_id": only_doc_id}]}
        else:
            where_filter = {"$and": [{"owner": owner_tag}, {"document_id": {"$in": sorted(list(owned_doc_ids))}}]}

    try:
        raw_chunks = query_similar_chunks(
            query_text=retrieval_query,
            top_k=top_k,
            document_id=target_doc_id,
            where=where_filter,
            collection_name=collection_name,
            persist_directory=persist_directory,
            query_embedding=query_embedding,
        )
    except VectorStoreError as e:
        logger.error("RAG vector store retrieval error: %s", e)
        raise RAGRetrievalError(f"Failed to retrieve relevant document chunks: {e}") from e
    except Exception as e:
        logger.error("Unexpected RAG retrieval error: %s", e)
        raise RAGRetrievalError(f"Unexpected error during vector retrieval: {e}") from e

    # 6. Post-verify ownership and enforce relevance threshold (`max_distance` and `min_similarity`)
    verified_sources: List[Dict[str, Any]] = []
    for item in raw_chunks or []:
        chunk_text_val = str(item.get("text", "")).strip()
        if not chunk_text_val:
            continue

        meta = item.get("metadata") or {}
        chunk_doc_id = str(item.get("document_id") or meta.get("document_id") or "").strip()
        chunk_owner = meta.get("owner")

        if chunk_owner is not None and chunk_owner != owner_tag:
            continue

        if chunk_doc_id in forbidden_doc_ids:
            continue

        if target_doc_id is not None and chunk_doc_id != target_doc_id:
            continue

        if owned_doc_ids and chunk_doc_id not in owned_doc_ids:
            continue

        raw_dist = item.get("distance")
        dist_val: Optional[float] = float(raw_dist) if raw_dist is not None else None
        similarity_val: Optional[float] = (
            round(max(0.0, 1.0 - dist_val), 4) if dist_val is not None else None
        )

        if max_distance is not None and dist_val is not None and dist_val > max_distance:
            continue

        if min_similarity is not None and similarity_val is not None and similarity_val < min_similarity:
            continue

        verified_sources.append({
            "chunk_id": item.get("chunk_id", ""),
            "text": chunk_text_val,
            "document_id": chunk_doc_id,
            "filename": item.get("filename") or meta.get("filename") or "untitled",
            "chunk_index": int(item.get("chunk_index", meta.get("chunk_index", 0))),
            "distance": dist_val,
            "similarity": similarity_val,
        })
    retrieval_ms = (time.perf_counter() - t_ret_start) * 1000.0

    # 7. Grounded fallback when no chunks meet the relevance threshold
    if not verified_sources:
        total_ms = (time.perf_counter() - t_start) * 1000.0
        return _build_no_answer_result(
            cleaned_question,
            target_doc_id,
            contextualized_query=retrieval_query,
            timings_ms={
                "contextualization_ms": round(contextualization_ms, 2),
                "embedding_ms": round(embedding_ms, 2),
                "retrieval_ms": round(retrieval_ms, 2),
                "generation_ms": 0.0,
                "total_ms": round(total_ms, 2),
            },
        )

    # 8. Build prompt (preserving original question) and call local Ollama LLM
    t_gen_start = time.perf_counter()
    system_prompt, user_prompt = build_rag_prompt(
        cleaned_question,
        verified_sources,
        history=validated_history,
        contextualized_query=retrieval_query,
    )

    try:
        generated_answer = generate(
            prompt=user_prompt,
            system_prompt=system_prompt,
            model=model,
            temperature=0.1,
        )
    except OllamaError as e:
        logger.error("RAG LLM generation error: %s", e)
        raise RAGGenerationError(f"Failed to generate answer with local LLM: {e}") from e
    except Exception as e:
        logger.error("Unexpected RAG LLM generation error: %s", e)
        raise RAGGenerationError(f"Unexpected error during answer generation: {e}") from e
    generation_ms = (time.perf_counter() - t_gen_start) * 1000.0
    total_ms = (time.perf_counter() - t_start) * 1000.0

    timings_dict = {
        "contextualization_ms": round(contextualization_ms, 2),
        "embedding_ms": round(embedding_ms, 2),
        "retrieval_ms": round(retrieval_ms, 2),
        "generation_ms": round(generation_ms, 2),
        "total_ms": round(total_ms, 2),
    }

    final_answer = generated_answer.strip() if generated_answer and generated_answer.strip() else ""

    # 9. If the model reports that the answer is not in the notes, return grounded no-answer with empty sources
    if _is_no_answer_response(final_answer):
        return _build_no_answer_result(
            cleaned_question,
            target_doc_id,
            contextualized_query=retrieval_query,
            timings_ms=timings_dict,
        )

    primary = verified_sources[0]

    return {
        "question": cleaned_question,
        "contextualized_query": retrieval_query,
        "answer": final_answer,
        "has_answer": True,
        "sources": verified_sources,
        "retrieved_chunks": verified_sources,
        "document_id": primary["document_id"],
        "filename": primary["filename"],
        "chunk_index": primary["chunk_index"],
        "distance": primary["distance"],
        "similarity": primary["similarity"],
        "timings_ms": timings_dict,
    }
