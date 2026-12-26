import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.services.rag_orchestrator import rag_orchestrator
from app.services.retriever import hybrid_retriever

DATASET_PATH = Path(__file__).resolve().parent / "test_questions.json"


def load_eval_dataset() -> List[Dict[str, Any]]:
    return json.loads(DATASET_PATH.read_text(encoding="utf-8"))


def evaluate_retrieval_suite(
    top_k: int = 5,
    use_hybrid: bool = True,
    deduplicate: bool = True,
    relevance_threshold: float = 0.58,
) -> Dict[str, Any]:
    """
    Evaluate retrieval quality across the curated 26-question benchmark:
    - Precision@K (fraction of retrieved chunks from expected source)
    - Recall@K (1.0 if expected source appears in Top-K, else 0.0)
    - Mean Reciprocal Rank (MRR)
    - Keyword Hit Rate in Top-K context
    - Unanswerable Abstention Gate Accuracy
    """
    dataset = load_eval_dataset()
    answerable_items = [q for q in dataset if q.get("answerable", True)]
    unanswerable_items = [q for q in dataset if not q.get("answerable", True)]

    precision_scores: List[float] = []
    recall_scores: List[float] = []
    mrr_scores: List[float] = []
    keyword_hits: List[float] = []
    details: List[Dict[str, Any]] = []

    for item in answerable_items:
        ret = hybrid_retriever.retrieve(
            query=item["question"],
            category_scope="all_public",
            top_k=top_k,
            use_hybrid=use_hybrid,
            deduplicate=deduplicate,
            relevance_threshold=relevance_threshold,
        )
        chunks = ret["chunks"]
        expected_src = item["expected_source"]
        retrieved_sources = [c["metadata"].get("filename", "") for c in chunks]
        relevant_flags = [1 if expected_src in src else 0 for src in retrieved_sources]

        prec = sum(relevant_flags) / len(chunks) if chunks else 0.0
        rec = 1.0 if any(relevant_flags) else 0.0
        rr = 0.0
        for idx, flag in enumerate(relevant_flags, 1):
            if flag:
                rr = 1.0 / idx
                break

        combined_ctx = " ".join(c["text"].lower() for c in chunks)
        exp_kws = item.get("expected_keywords", [])
        kw_hit = (
            sum(1 for kw in exp_kws if kw.lower() in combined_ctx) / len(exp_kws)
            if exp_kws
            else 1.0
        )

        precision_scores.append(prec)
        recall_scores.append(rec)
        mrr_scores.append(rr)
        keyword_hits.append(kw_hit)

        details.append(
            {
                "id": item["id"],
                "question": item["question"],
                "question_type": item["question_type"],
                "expected_source": expected_src,
                "top_retrieved_sources": retrieved_sources[:3],
                "sufficient_context": ret["sufficient_context"],
                "max_dense_score": ret["max_dense_score"],
                "precision_at_k": round(prec, 3),
                "recall_at_k": round(rec, 3),
                "reciprocal_rank": round(rr, 3),
                "keyword_coverage": round(kw_hit, 3),
                "status": "PASS" if (rec == 1.0 and kw_hit >= 0.6 and ret["sufficient_context"]) else "FAIL",
            }
        )

    abstained_correctly = 0
    for item in unanswerable_items:
        ret = hybrid_retriever.retrieve(
            query=item["question"],
            category_scope="all_public",
            top_k=top_k,
            use_hybrid=use_hybrid,
            deduplicate=deduplicate,
            relevance_threshold=relevance_threshold,
        )
        abstained = not ret["sufficient_context"]
        if abstained:
            abstained_correctly += 1
        details.append(
            {
                "id": item["id"],
                "question": item["question"],
                "question_type": item["question_type"],
                "expected_source": None,
                "top_retrieved_sources": [c["metadata"].get("filename", "") for c in ret["chunks"][:3]],
                "sufficient_context": ret["sufficient_context"],
                "max_dense_score": ret["max_dense_score"],
                "precision_at_k": None,
                "recall_at_k": None,
                "reciprocal_rank": None,
                "keyword_coverage": None,
                "status": "PASS" if abstained else "FAIL",
            }
        )

    n = len(answerable_items) or 1
    nu = len(unanswerable_items) or 1
    return {
        "config": {
            "top_k": top_k,
            "use_hybrid": use_hybrid,
            "deduplicate": deduplicate,
            "relevance_threshold": relevance_threshold,
        },
        "summary": {
            "total_questions": len(dataset),
            "answerable_count": len(answerable_items),
            "unanswerable_count": len(unanswerable_items),
            "precision_at_k": round(sum(precision_scores) / n, 3),
            "recall_at_k": round(sum(recall_scores) / n, 3),
            "mrr": round(sum(mrr_scores) / n, 3),
            "keyword_coverage": round(sum(keyword_hits) / n, 3),
            "abstention_accuracy": round(abstained_correctly / nu, 3),
        },
        "results": details,
    }


def run_ablation_comparison() -> List[Dict[str, Any]]:
    """Compare retrieval configurations (Dense-Only vs Hybrid vs Hybrid+Dedup across Top-K)."""
    configs = [
        {"label": "Dense Only (No Dedup, K=4)", "top_k": 4, "use_hybrid": False, "deduplicate": False},
        {"label": "Hybrid Dense+BM25 (No Dedup, K=4)", "top_k": 4, "use_hybrid": True, "deduplicate": False},
        {"label": "Hybrid + Dedup (K=3)", "top_k": 3, "use_hybrid": True, "deduplicate": True},
        {"label": "Hybrid + Dedup (K=5, Production)", "top_k": 5, "use_hybrid": True, "deduplicate": True},
    ]
    rows = []
    for cfg in configs:
        res = evaluate_retrieval_suite(
            top_k=cfg["top_k"],
            use_hybrid=cfg["use_hybrid"],
            deduplicate=cfg["deduplicate"],
        )
        rows.append({"configuration": cfg["label"], **res["summary"]})
    return rows


async def evaluate_end_to_end_llm(provider: Optional[str] = None, model: Optional[str] = None) -> Dict[str, Any]:
    """Run full RAG answer generation & citation accuracy evaluation across the benchmark dataset."""
    dataset = load_eval_dataset()
    rows = []
    correct_count = 0
    citation_correct = 0
    abstention_ok = 0
    answerable_total = 0
    unanswerable_total = 0

    for item in dataset:
        res = await rag_orchestrator.answer_question(
            question=item["question"],
            category_scope="all_public",
            provider=provider,
            model=model,
            persist_history=False,
        )
        ans_low = res["answer"].lower()
        sources = [s.get("document", "") for s in res["sources"]]
        if item.get("answerable", True):
            answerable_total += 1
            kws = item.get("expected_keywords", [])
            kw_ok = all(kw.lower() in ans_low for kw in kws) if kws else res["grounded"]
            cit_ok = any(item["expected_source"] in s for s in sources) if item["expected_source"] else True
            if kw_ok and res["grounded"]:
                correct_count += 1
            if cit_ok:
                citation_correct += 1
            status = "PASS" if (kw_ok and cit_ok and res["grounded"]) else "FAIL"
        else:
            unanswerable_total += 1
            abstained = res["abstained"] or not res["grounded"]
            if abstained:
                abstention_ok += 1
            status = "PASS" if abstained else "FAIL"

        rows.append(
            {
                "id": item["id"],
                "question": item["question"],
                "question_type": item["question_type"],
                "expected_answer": item["expected_answer"],
                "actual_answer": res["answer"],
                "grounded": res["grounded"],
                "confidence": res["confidence"],
                "sources": sources,
                "status": status,
            }
        )

    return {
        "summary": {
            "total": len(dataset),
            "answer_correctness": round(correct_count / max(1, answerable_total), 3),
            "citation_accuracy": round(citation_correct / max(1, answerable_total), 3),
            "abstention_accuracy": round(abstention_ok / max(1, unanswerable_total), 3),
            "hallucination_rate": round(1.0 - (abstention_ok / max(1, unanswerable_total)), 3),
        },
        "results": rows,
    }


if __name__ == "__main__":
    from app.services.seed_service import seed_initial_workspace

    seed_initial_workspace(build_indexes=True)
    ablation = run_ablation_comparison()
    print(json.dumps(ablation, indent=2))
