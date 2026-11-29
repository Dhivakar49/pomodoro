"""
Deterministic RAG Evaluation and Performance Benchmarking module for FocusAI (Phase 4F).
Provides:
1. A maintainable evaluation dataset grounded in `FocusAI_Test_Notes_Machine_Learning.pdf`.
2. Deterministic retrieval evaluation (Recall@K, Precision@K, source hit rate, irrelevant source exclusion).
3. Deterministic answer evaluation (expected answer point coverage, groundedness in retrieved chunks,
   forbidden claim checks, and unanswerable no-answer verification).
4. Stage-by-stage performance measurement aggregation (contextualization, embedding, retrieval, generation, total).
"""

import re
import time
from typing import Any, Dict, List, Optional, Union

from .rag_service import DEFAULT_TOP_K, answer_question

ML_EVALUATION_DOCUMENT_FILENAME = "FocusAI_Test_Notes_Machine_Learning.pdf"

# Canonical evaluation dataset strictly grounded in FocusAI_Test_Notes_Machine_Learning.pdf
ML_EVALUATION_DATASET: List[Dict[str, Any]] = [
    {
        "id": "ml_definition",
        "question": "Define Machine Learning.",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "artificial intelligence",
            "learn patterns",
            "data",
            "predictions",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [1],
    },
    {
        "id": "supervised_vs_unsupervised",
        "question": "Differentiate supervised and unsupervised learning.",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "labelled examples",
            "unlabelled data",
            "clusters",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [1],
    },
    {
        "id": "classification_vs_regression",
        "question": "Distinguish classification from regression.",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "discrete category",
            "spam",
            "continuous numerical value",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [1, 2],
    },
    {
        "id": "validation_set_purpose",
        "question": "What is the purpose of a validation set?",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "compare models",
            "tune hyperparameters",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [2],
    },
    {
        "id": "overfitting_and_reduction",
        "question": "Define overfitting and mention two ways to reduce it.",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "noise",
            "training data",
            "regularization",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [2, 3],
    },
    {
        "id": "f1_score_classification_metric",
        "question": "Is F1-score a classification metric or a regression metric?",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "classification",
        ],
        "forbidden_answer_claims": [
            "f1-score is a regression metric",
            "listed under regression metrics",
        ],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [3],
    },
    {
        "id": "kmeans_steps_ordered",
        "question": "List the main steps of K-means.",
        "history": None,
        "answerable": True,
        "expected_answer_points": [
            "clusters",
            "centroids",
            "nearest centroid",
            "means",
            "stabilize",
        ],
        "forbidden_answer_claims": [
            "order is not specified",
            "exact order is not mentioned",
        ],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [3],
    },
    {
        "id": "multi_turn_follow_up_example",
        "question": "Give me an example.",
        "history": [
            {"role": "user", "content": "What is supervised learning?"},
            {
                "role": "assistant",
                "content": "Supervised learning uses labelled examples. Common tasks are classification and regression.",
            },
        ],
        "answerable": True,
        "expected_answer_points": [
            "classification",
            "spam",
        ],
        "forbidden_answer_claims": [],
        "expected_filename": ML_EVALUATION_DOCUMENT_FILENAME,
        "expected_chunk_indices": [1, 2],
    },
    {
        "id": "unanswerable_quantum_entanglement",
        "question": "What is quantum entanglement?",
        "history": None,
        "answerable": False,
        "expected_answer_points": [],
        "forbidden_answer_claims": [],
        "expected_filename": None,
        "expected_chunk_indices": [],
    },
    {
        "id": "unanswerable_photosynthesis",
        "question": "How does photosynthesis convert light energy inside chloroplasts?",
        "history": None,
        "answerable": False,
        "expected_answer_points": [],
        "forbidden_answer_claims": [],
        "expected_filename": None,
        "expected_chunk_indices": [],
    },
]


def _normalize_for_match(text: str) -> str:
    """Lowercase and normalize whitespace/hyphens for deterministic phrase matching."""
    if not text:
        return ""
    cleaned = text.lower().replace("-", " ")
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


def _point_matches_text(point: str, text: str) -> bool:
    """
    Check whether an expected answer point appears in `text` (case-insensitive,
    normalizing British/American spelling variants like 'labelled'/'labeled').
    """
    norm_point = _normalize_for_match(point).replace("labelled", "labeled")
    norm_text = _normalize_for_match(text).replace("labelled", "labeled")
    if not norm_point or not norm_text:
        return False
    if norm_point in norm_text:
        return True
    # Check if all tokens of the expected point appear in the text
    tokens = [tok for tok in re.findall(r"[a-z0-9]+", norm_point) if len(tok) > 2]
    if tokens and all(tok in norm_text for tok in tokens):
        return True
    return False


def evaluate_retrieval(
    sources: List[Dict[str, Any]],
    eval_case: Dict[str, Any],
    k: int = DEFAULT_TOP_K,
) -> Dict[str, Any]:
    """
    Deterministically evaluate retrieved chunks against an evaluation dataset item.

    Metrics returned:
    - `expected_source_found`: True if at least one expected chunk index (or expected filename + answer points) is in top-K.
    - `recall_at_k`: Proportion of `expected_chunk_indices` present in the top-K retrieved sources.
    - `precision_at_k`: Proportion of top-K retrieved sources that belong to `expected_filename` and contain relevant content.
    - `irrelevant_sources_excluded`: True if unanswerable query returned 0 sources, or answerable query returned only expected document sources.
    - `retrieved_chunk_indices`: List of chunk indices in top-K.
    """
    top_sources = (sources or [])[:k]
    retrieved_indices = [int(s.get("chunk_index", -1)) for s in top_sources]
    retrieved_filenames = [str(s.get("filename", "")) for s in top_sources]

    answerable = bool(eval_case.get("answerable", True))
    expected_filename = eval_case.get("expected_filename")
    expected_indices = [int(idx) for idx in (eval_case.get("expected_chunk_indices") or [])]
    expected_points = eval_case.get("expected_answer_points") or []

    if not answerable:
        no_sources = len(top_sources) == 0
        return {
            "answerable": False,
            "expected_source_found": no_sources,
            "recall_at_k": 1.0 if no_sources else 0.0,
            "precision_at_k": 1.0 if no_sources else 0.0,
            "irrelevant_sources_excluded": no_sources,
            "retrieved_count": len(top_sources),
            "retrieved_chunk_indices": retrieved_indices,
        }

    if not top_sources:
        return {
            "answerable": True,
            "expected_source_found": False,
            "recall_at_k": 0.0,
            "precision_at_k": 0.0,
            "irrelevant_sources_excluded": True,
            "retrieved_count": 0,
            "retrieved_chunk_indices": [],
        }

    # Recall@K over expected_chunk_indices
    if expected_indices:
        matched_expected = [idx for idx in expected_indices if idx in retrieved_indices]
        recall_at_k = round(len(matched_expected) / len(expected_indices), 4)
        expected_source_found = len(matched_expected) > 0
    else:
        combined_text = " ".join(str(s.get("text", "")) for s in top_sources)
        matched_pts = [pt for pt in expected_points if _point_matches_text(pt, combined_text)]
        recall_at_k = round(len(matched_pts) / len(expected_points), 4) if expected_points else 1.0
        expected_source_found = recall_at_k > 0.0

    if expected_filename:
        expected_source_found = expected_source_found and (expected_filename in retrieved_filenames)

    # Precision@K: proportion of retrieved chunks that match expected_chunk_indices or contain an expected answer point
    relevant_retrieved = 0
    for src in top_sources:
        c_idx = int(src.get("chunk_index", -1))
        c_text = str(src.get("text", ""))
        c_file = str(src.get("filename", ""))
        file_ok = (not expected_filename) or (c_file == expected_filename)
        chunk_ok = (c_idx in expected_indices) or any(_point_matches_text(pt, c_text) for pt in expected_points)
        if file_ok and chunk_ok:
            relevant_retrieved += 1

    precision_at_k = round(relevant_retrieved / len(top_sources), 4)
    irrelevant_excluded = all(
        (not expected_filename) or (fn == expected_filename) for fn in retrieved_filenames
    )

    return {
        "answerable": True,
        "expected_source_found": expected_source_found,
        "recall_at_k": recall_at_k,
        "precision_at_k": precision_at_k,
        "irrelevant_sources_excluded": irrelevant_excluded,
        "retrieved_count": len(top_sources),
        "retrieved_chunk_indices": retrieved_indices,
    }


def evaluate_answer(
    rag_result: Dict[str, Any],
    eval_case: Dict[str, Any],
) -> Dict[str, Any]:
    """
    Deterministically evaluate a RAG answer against expected answer points,
    retrieved context grounding, forbidden claims, and unanswerable behavior.
    """
    answerable = bool(eval_case.get("answerable", True))
    has_answer = bool(rag_result.get("has_answer", False))
    answer_text = str(rag_result.get("answer", "")).strip()
    sources = rag_result.get("sources") or []
    expected_points = eval_case.get("expected_answer_points") or []
    forbidden_claims = eval_case.get("forbidden_answer_claims") or []

    has_answer_matches = (has_answer == answerable)

    if not answerable:
        no_sources = len(sources) == 0
        passed = (not has_answer) and no_sources
        return {
            "answerable": False,
            "has_answer": has_answer,
            "has_answer_matches_expectation": has_answer_matches,
            "expected_points_found": [],
            "missing_points": [],
            "answer_point_coverage": 1.0 if passed else 0.0,
            "forbidden_claims_found": [],
            "is_grounded_in_context": passed,
            "irrelevant_sources_excluded": no_sources,
            "passed": passed,
        }

    found_points: List[str] = []
    missing_points: List[str] = []
    for pt in expected_points:
        if _point_matches_text(pt, answer_text):
            found_points.append(pt)
        else:
            missing_points.append(pt)

    coverage = round(len(found_points) / len(expected_points), 4) if expected_points else 1.0

    forbidden_found: List[str] = []
    for claim in forbidden_claims:
        if _point_matches_text(claim, answer_text):
            forbidden_found.append(claim)

    # Deterministic lexical grounding check against retrieved source text
    combined_source_text = " ".join(str(s.get("text", "")) for s in sources)
    norm_sources = _normalize_for_match(combined_source_text).replace("labelled", "labeled")
    answer_tokens = [
        tok
        for tok in re.findall(r"[a-z0-9]+", _normalize_for_match(answer_text).replace("labelled", "labeled"))
        if len(tok) > 3
    ]
    if answer_tokens and norm_sources:
        supported_tokens = [tok for tok in answer_tokens if tok in norm_sources]
        token_grounding_ratio = round(len(supported_tokens) / len(answer_tokens), 4)
    else:
        token_grounding_ratio = 0.0

    is_grounded = (
        has_answer
        and len(sources) > 0
        and len(forbidden_found) == 0
        and token_grounding_ratio >= 0.45
    )

    passed = (
        has_answer_matches
        and coverage >= 0.5
        and len(forbidden_found) == 0
        and is_grounded
    )

    return {
        "answerable": True,
        "has_answer": has_answer,
        "has_answer_matches_expectation": has_answer_matches,
        "expected_points_found": found_points,
        "missing_points": missing_points,
        "answer_point_coverage": coverage,
        "forbidden_claims_found": forbidden_found,
        "token_grounding_ratio": token_grounding_ratio,
        "is_grounded_in_context": is_grounded,
        "irrelevant_sources_excluded": True,
        "passed": passed,
    }


def evaluate_rag_dataset(
    dataset: Optional[List[Dict[str, Any]]] = None,
    user: Any = None,
    session_key: Optional[str] = None,
    document_id: Optional[Union[int, str]] = None,
    top_k: int = DEFAULT_TOP_K,
    persist_directory: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Execute the RAG evaluation suite across `dataset` (defaulting to `ML_EVALUATION_DATASET`),
    computing retrieval metrics, deterministic answer quality metrics, and stage-by-stage latency statistics.
    """
    eval_items = dataset if dataset is not None else ML_EVALUATION_DATASET
    case_reports: List[Dict[str, Any]] = []

    ctx_times: List[float] = []
    emb_times: List[float] = []
    ret_times: List[float] = []
    gen_times: List[float] = []
    tot_times: List[float] = []

    for item in eval_items:
        t0 = time.perf_counter()
        result = answer_question(
            question=item["question"],
            document_id=document_id,
            user=user,
            session_key=session_key,
            history=item.get("history"),
            top_k=top_k,
            persist_directory=persist_directory,
        )
        measured_total_ms = round((time.perf_counter() - t0) * 1000.0, 2)

        timings = result.get("timings_ms") or {
            "contextualization_ms": 0.0,
            "embedding_ms": 0.0,
            "retrieval_ms": 0.0,
            "generation_ms": 0.0,
            "total_ms": measured_total_ms,
        }

        ctx_times.append(float(timings.get("contextualization_ms", 0.0)))
        emb_times.append(float(timings.get("embedding_ms", 0.0)))
        ret_times.append(float(timings.get("retrieval_ms", 0.0)))
        gen_times.append(float(timings.get("generation_ms", 0.0)))
        tot_times.append(float(timings.get("total_ms", measured_total_ms)))

        retrieval_eval = evaluate_retrieval(result.get("sources") or [], item, k=top_k)
        answer_eval = evaluate_answer(result, item)

        case_reports.append({
            "id": item.get("id", item["question"]),
            "question": item["question"],
            "contextualized_query": result.get("contextualized_query", item["question"]),
            "answerable": bool(item.get("answerable", True)),
            "has_answer": result.get("has_answer", False),
            "answer": result.get("answer", ""),
            "retrieval_metrics": retrieval_eval,
            "answer_metrics": answer_eval,
            "timings_ms": timings,
        })

    total_cases = len(case_reports)
    answerable_reports = [r for r in case_reports if r["answerable"]]
    unanswerable_reports = [r for r in case_reports if not r["answerable"]]

    def _avg(values: List[float]) -> float:
        return round(sum(values) / len(values), 4) if values else 0.0

    mean_recall = _avg([r["retrieval_metrics"]["recall_at_k"] for r in case_reports])
    mean_precision = _avg([r["retrieval_metrics"]["precision_at_k"] for r in case_reports])
    source_hit_rate = _avg([1.0 if r["retrieval_metrics"]["expected_source_found"] else 0.0 for r in case_reports])
    unanswerable_exclusion_rate = _avg(
        [1.0 if r["retrieval_metrics"]["irrelevant_sources_excluded"] else 0.0 for r in unanswerable_reports]
    ) if unanswerable_reports else 1.0

    mean_coverage = _avg([r["answer_metrics"]["answer_point_coverage"] for r in case_reports])
    grounded_rate = _avg([1.0 if r["answer_metrics"]["is_grounded_in_context"] else 0.0 for r in case_reports])
    overall_pass_rate = _avg([1.0 if r["answer_metrics"]["passed"] else 0.0 for r in case_reports])

    performance_summary = {
        "avg_contextualization_ms": round(_avg(ctx_times), 2),
        "avg_embedding_ms": round(_avg(emb_times), 2),
        "avg_retrieval_ms": round(_avg(ret_times), 2),
        "avg_generation_ms": round(_avg(gen_times), 2),
        "avg_total_ms": round(_avg(tot_times), 2),
        "total_suite_ms": round(sum(tot_times), 2),
    }

    return {
        "total_cases": total_cases,
        "answerable_cases": len(answerable_reports),
        "unanswerable_cases": len(unanswerable_reports),
        "retrieval_summary": {
            "mean_recall_at_k": mean_recall,
            "mean_precision_at_k": mean_precision,
            "source_hit_rate": source_hit_rate,
            "unanswerable_exclusion_rate": unanswerable_exclusion_rate,
        },
        "answer_summary": {
            "mean_answer_point_coverage": mean_coverage,
            "grounded_pass_rate": grounded_rate,
            "overall_pass_rate": overall_pass_rate,
        },
        "performance_summary_ms": performance_summary,
        "cases": case_reports,
    }
