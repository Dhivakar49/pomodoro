import json
import logging
import os
from typing import Any, Dict, Optional, Tuple

from django.http import JsonResponse
from django.views.decorators.csrf import csrf_exempt
from rest_framework.decorators import api_view, parser_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from ai_engine.quiz_generator import generate_quiz
from ai_engine.rag_service import (
    InvalidQuestionError,
    RAGEmbeddingError,
    RAGGenerationError,
    RAGRetrievalError,
    RAGServiceError,
    UnauthorizedDocumentAccessError,
    answer_question,
)
from ai_engine.summarizer import summarize
from ai_engine.text_extractor import extract_text
from ai_engine.vector_store import (
    VectorStoreError,
    delete_document_chunks,
    index_document,
)
from .models import Document

logger = logging.getLogger(__name__)


def _resolve_request_ownership(request, create_session: bool = False) -> Tuple[Any, Optional[str], str]:
    """
    Resolve ownership fields `(user, session_key, owner_tag)` from a Django/DRF request.
    If the user is unauthenticated and `create_session=True`, ensures a Django session key is created.
    """
    user = getattr(request, "user", None)
    if user is not None and getattr(user, "is_authenticated", False):
        return user, None, f"user_{user.pk}"

    session = getattr(request, "session", None)
    if session is not None:
        if create_session and not session.session_key:
            session.create()
        if session.session_key:
            return None, session.session_key, f"session_{session.session_key}"

    return None, None, "anonymous"


def _resolve_document_owner_tag(doc: Document, request=None) -> str:
    """Resolve the canonical owner metadata tag (`user_<id>` or `session_<key>`) for a Document."""
    if getattr(doc, "user_id", None) is not None:
        return f"user_{doc.user_id}"
    if getattr(doc, "session_key", None):
        return f"session_{doc.session_key}"
    if request is not None:
        _, _, owner_tag = _resolve_request_ownership(request, create_session=False)
        return owner_tag
    return "anonymous"


def _request_owns_document(request, doc: Document) -> bool:
    """Verify whether the current request is authorized to access or delete `doc`."""
    user, session_key, _ = _resolve_request_ownership(request, create_session=False)
    if doc.user_id is not None:
        return user is not None and user.pk == doc.user_id
    if doc.session_key:
        return user is None and session_key == doc.session_key
    # Legacy unowned documents created without user/session context
    return user is None and session_key is None


def index_uploaded_document(
    doc: Document,
    request=None,
    persist_directory: Optional[str] = None,
    collection_name: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Index (or re-index) a saved Django Document instance into ChromaDB.
    Uses `doc.id` as the stable document identifier and stores the actual
    filename (`doc.title` or basename of `doc.file.name`) and `owner` as metadata.
    """
    actual_filename = doc.title or (os.path.basename(doc.file.name) if doc.file else "untitled")
    owner_tag = _resolve_document_owner_tag(doc, request=request)
    extra_meta: Dict[str, Any] = {"owner": owner_tag}

    kwargs: Dict[str, Any] = {
        "document_id": doc.id,
        "text": doc.extracted_text or "",
        "filename": actual_filename,
        "extra_metadata": extra_meta,
    }
    if persist_directory is not None:
        kwargs["persist_directory"] = persist_directory
    if collection_name is not None:
        kwargs["collection_name"] = collection_name

    return index_document(**kwargs)


@api_view(['GET'])
def list_documents(request):
    """List uploaded documents scoped to the current authenticated user or session."""
    user, session_key, _ = _resolve_request_ownership(request, create_session=False)
    if user is not None:
        documents = Document.objects.filter(user=user).order_by('-uploaded_at')
    elif session_key:
        documents = Document.objects.filter(user__isnull=True, session_key=session_key).order_by('-uploaded_at')
    else:
        documents = Document.objects.none()

    docs_data = [{
        'id': doc.id,
        'title': doc.title,
        'file_name': doc.file.name if doc.file else '',
        'uploaded_at': doc.uploaded_at
    } for doc in documents]
    return Response(docs_data)


@csrf_exempt
@api_view(['POST'])
@parser_classes([MultiPartParser, FormParser])
def upload_document(request):
    try:
        if 'file' not in request.FILES:
            return Response({"error": "No file uploaded"}, status=400)

        file = request.FILES['file']
        original_filename = os.path.basename(file.name) if file.name else "untitled"
        owner_user, owner_session_key, _ = _resolve_request_ownership(request, create_session=True)

        # 1. Create document record first with owner assignment so it has a stable primary key (doc.id)
        doc = Document.objects.create(
            user=owner_user,
            session_key=owner_session_key,
            file=file,
            title=original_filename,
            extracted_text="",
        )

        text = ""
        summary = ""
        quiz: Any = "Could not generate quiz questions."
        indexing_status = "skipped"
        chunks_indexed = 0
        indexing_error: Optional[str] = None

        # 2. Extract text from the uploaded file and persist immediately
        try:
            if hasattr(file, "seek"):
                file.seek(0)
            text = extract_text(file)
            doc.extracted_text = text
            doc.save(update_fields=['extracted_text'])
        except Exception as extract_err:
            logger.error(
                "Text extraction failed for document id=%s filename='%s': %s",
                doc.id,
                original_filename,
                extract_err,
            )
            text = ""
            summary = f"Error processing file: {str(extract_err)}"
            quiz = "Could not generate quiz questions."
            indexing_status = "skipped"

        # 3. If text was extracted, index into ChromaDB and generate summary & quiz
        if text and text.strip():
            try:
                index_result = index_uploaded_document(doc, request=request)
                chunks_indexed = index_result.get("chunks_indexed", 0)
                indexing_status = "indexed" if chunks_indexed > 0 else "skipped"
                logger.info(
                    "Successfully indexed document id=%s filename='%s' (%d chunks)",
                    doc.id,
                    original_filename,
                    chunks_indexed,
                )
            except Exception as idx_err:
                indexing_status = "failed"
                indexing_error = str(idx_err)
                logger.error(
                    "ChromaDB indexing failed for document id=%s filename='%s': %s",
                    doc.id,
                    original_filename,
                    idx_err,
                )

            try:
                summary = summarize(text)
                quiz = generate_quiz(text)
            except Exception as ai_err:
                logger.error(
                    "AI summary/quiz generation failed for document id=%s filename='%s': %s",
                    doc.id,
                    original_filename,
                    ai_err,
                )
                summary = f"Error processing file: {str(ai_err)}"
                quiz = "Could not generate quiz questions."

        response_payload = {
            "message": "File uploaded successfully",
            "file_id": doc.id,
            "file_name": doc.file.name,
            "summary": summary,
            "quiz": quiz,
            "extracted_text_length": len(text),
            "ai_provider": os.getenv("AI_PROVIDER", "ollama"),
            "indexed": indexing_status == "indexed",
            "indexing_status": indexing_status,
            "chunks_indexed": chunks_indexed,
        }
        if indexing_error:
            response_payload["indexing_error"] = indexing_error

        return Response(response_payload)
    except Exception as e:
        logger.error("Unexpected document upload error: %s", e)
        return Response({"error": f"Upload error: {str(e)}"}, status=500)


@csrf_exempt
@api_view(['DELETE'])
def delete_document(request, doc_id):
    try:
        document = Document.objects.get(id=doc_id)
        if not _request_owns_document(request, document):
            return Response({"error": "Document not found"}, status=404)

        # Remove document chunks from ChromaDB before deleting the DB record
        chunks_deleted = 0
        try:
            chunks_deleted = delete_document_chunks(document_id=document.id)
            logger.info(
                "Deleted %d ChromaDB chunks for document id=%s filename='%s'",
                chunks_deleted,
                document.id,
                document.title,
            )
        except VectorStoreError as vs_err:
            logger.error(
                "Failed to delete ChromaDB chunks for document id=%s: %s",
                document.id,
                vs_err,
            )

        if document.file:
            document.file.delete(save=False)
        document.delete()

        return Response(
            {
                "message": "Document deleted successfully",
                "chunks_deleted": chunks_deleted,
            },
            status=200,
        )
    except Document.DoesNotExist:
        return Response({"error": "Document not found"}, status=404)
    except Exception as e:
        logger.error("Unexpected error deleting document id=%s: %s", doc_id, e)
        return Response({"error": str(e)}, status=500)


@csrf_exempt
def ask_rag_question(request):
    """
    POST /api/rag/ask/ (and POST /api/documents/ask/)
    Exposes the RAG question-answering service over the current user's or session's documents.
    """
    if request.method != "POST":
        return JsonResponse(
            {
                "success": False,
                "error": f"Method '{request.method}' not allowed. Only POST requests are supported.",
            },
            status=405,
        )

    # Parse and validate JSON body
    try:
        raw_body = request.body.decode("utf-8") if request.body else ""
        if not raw_body or not raw_body.strip():
            return JsonResponse(
                {"success": False, "error": "Request body must contain valid JSON."},
                status=400,
            )
        payload = json.loads(raw_body)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return JsonResponse(
            {"success": False, "error": "Invalid JSON in request body."},
            status=400,
        )

    if not isinstance(payload, dict):
        return JsonResponse(
            {"success": False, "error": "Request body must be a JSON object."},
            status=400,
        )

    question = payload.get("question")
    raw_doc_id = payload.get("document_id", None)
    raw_history = payload.get("history", None)

    # Validate optional document_id when provided
    normalized_doc_id: Optional[int] = None
    if raw_doc_id is not None and raw_doc_id != "":
        if isinstance(raw_doc_id, bool):
            return JsonResponse(
                {"success": False, "error": "Invalid document_id: must be a positive integer."},
                status=400,
            )
        try:
            parsed_id = int(str(raw_doc_id).strip())
            if parsed_id <= 0:
                raise ValueError("document_id must be positive")
            normalized_doc_id = parsed_id
        except (ValueError, TypeError):
            return JsonResponse(
                {"success": False, "error": "Invalid document_id: must be a positive integer."},
                status=400,
            )

    # Resolve authenticated user or session ownership (ensuring session exists for anonymous users)
    owner_user, owner_session_key, _ = _resolve_request_ownership(request, create_session=True)

    try:
        rag_result = answer_question(
            question=question,
            document_id=normalized_doc_id,
            user=owner_user,
            session_key=owner_session_key,
            history=raw_history,
        )
        return JsonResponse(
            {
                "success": True,
                **rag_result,
            },
            status=200,
        )
    except InvalidQuestionError as e:
        logger.warning("Invalid RAG question request: %s", e)
        return JsonResponse(
            {"success": False, "error": str(e)},
            status=400,
        )
    except UnauthorizedDocumentAccessError as e:
        logger.warning("Unauthorized RAG document access attempt: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "You do not have permission to access the requested document.",
            },
            status=403,
        )
    except RAGEmbeddingError as e:
        logger.error("RAG embedding failure: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "Failed to generate question embedding with the local AI service.",
            },
            status=500,
        )
    except RAGRetrievalError as e:
        logger.error("RAG vector retrieval failure: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "Failed to retrieve document context from the vector store.",
            },
            status=500,
        )
    except RAGGenerationError as e:
        logger.error("RAG LLM generation failure: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "Failed to generate an answer from the local language model.",
            },
            status=500,
        )
    except RAGServiceError as e:
        logger.error("RAG service error: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "An error occurred while processing your question.",
            },
            status=500,
        )
    except Exception as e:
        logger.error("Unexpected error in RAG ask endpoint: %s", e)
        return JsonResponse(
            {
                "success": False,
                "error": "An unexpected internal server error occurred.",
            },
            status=500,
        )
