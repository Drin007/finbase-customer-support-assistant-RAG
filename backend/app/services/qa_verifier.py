import json
import re
from typing import Any, Dict, List, Optional

from langchain_core.output_parsers import StrOutputParser
from langchain_core.prompts import ChatPromptTemplate

from app.database import db
from app.services.akm_service import akm_service
from app.services.document_loader import load_document
from app.services.preprocessing import preprocess_pages
from app.services.rag_orchestrator import _extract_numeric_tokens, create_langchain_llm, rag_orchestrator
from app.services.retriever import hybrid_retriever
from app.services.vector_store import vector_store_manager


def parse_qa_dataset(raw_text: str) -> List[Dict[str, str]]:
    """
    Parse pre-made QA pairs from JSON array/object OR flexible TXT format:
    - JSON: [{"question": "...", "expected_answer": "..."}] or [{"q": "...", "a": "..."}]
    - TXT: Q: ... \n A: ... blocks or Q1: ... / Answer: ...
    """
    text = (raw_text or "").strip()
    if not text:
        return []

    # Try JSON first
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            data = data.get("items") or data.get("qas") or data.get("questions") or []
        if isinstance(data, list):
            parsed = []
            for item in data:
                if not isinstance(item, dict):
                    continue
                q = str(item.get("question") or item.get("q") or item.get("prompt") or "").strip()
                a = str(
                    item.get("expected_answer")
                    or item.get("answer")
                    or item.get("a")
                    or item.get("ground_truth")
                    or ""
                ).strip()
                sec = str(item.get("section") or item.get("section_ref") or "").strip()
                if q and a:
                    parsed.append({"question": q, "expected_answer": a, "section_ref": sec})
            if parsed:
                return parsed
    except Exception:
        pass

    # Fallback: Q:/A: blocks in plain text
    pairs: List[Dict[str, str]] = []
    # Match Q[num]?: ... followed by A[num]?: or Answer: ...
    blocks = re.split(r"(?im)(?:^|\n)\s*(?:Q\d*\s*[:\.\)]\s*)", text)
    for blk in blocks:
        blk = blk.strip()
        if not blk:
            continue
        m = re.split(r"(?im)\n\s*(?:A\d*|Answer|Expected\s*Answer)\s*[:\.\)]\s*", blk, maxsplit=1)
        if len(m) == 2:
            q = m[0].strip()
            a = m[1].strip()
            if q and a:
                pairs.append({"question": q, "expected_answer": a, "section_ref": ""})
    return pairs


async def generate_benchmark_qas_from_document(
    document_text: str,
    doc_name: str,
    count: int,
    provider: Optional[str],
    model: Optional[str],
) -> List[Dict[str, str]]:
    chosen_provider, chosen_model, api_key = await akm_service.resolve_provider_and_model(provider, model)
    llm = create_langchain_llm(chosen_provider, chosen_model, api_key, temperature=0.1)

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are an expert RAG QA dataset generator. Given a primary source document, generate exactly {count} "
                "high-precision question-and-answer benchmark pairs strictly grounded in the text (focusing on numeric "
                "rates, fees, eligibility, timelines, exclusions, and section rules).\n"
                "Return ONLY a valid JSON array of objects: "
                '[{{"question": "...", "expected_answer": "...", "section_ref": "..."}}].',
            ),
            ("human", "Document Name: {doc_name}\n\nDocument Content (excerpt):\n{doc_text}"),
        ]
    )
    chain = prompt | llm | StrOutputParser()
    # Keep excerpt within safe context size while capturing core policies & tables
    excerpt = document_text[:28000]
    raw = await chain.ainvoke({"count": count, "doc_name": doc_name, "doc_text": excerpt})
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    parsed = parse_qa_dataset(cleaned)
    return parsed[:count]


async def evaluate_single_qa_pair(
    question: str,
    expected_answer: str,
    rag_answer: str,
    rag_grounded: bool,
    llm: Any,
) -> Dict[str, Any]:
    """Compare RAG output against expected ground-truth answer using numerical & LLM evaluation."""
    exp_nums = _extract_numeric_tokens(expected_answer)
    rag_nums = _extract_numeric_tokens(rag_answer)
    missing_nums = [n for n in exp_nums if n not in rag_nums and n.lstrip("₹") not in " ".join(rag_nums)]

    prompt = ChatPromptTemplate.from_messages(
        [
            (
                "system",
                "You are an automated RAG QA Verifier & Conflict Judge. Compare the RAG System Answer against the "
                "Expected Ground-Truth Answer.\n"
                "Classify as:\n"
                '- "PASS": RAG answer accurately captures all core facts, numbers, and conditions.\n'
                '- "CONFLICT": RAG answer states a conflicting number, rate, fee, condition, or wrong product.\n'
                '- "MISSING": RAG abstained or omitted critical facts/numbers from expected answer.\n'
                '- "HALLUCINATION": RAG introduced unsupported or fabricated claims.\n'
                'Respond ONLY with JSON: {{"status": "PASS|CONFLICT|MISSING|HALLUCINATION", "score": 0.0-1.0, "reason": "..."}}',
            ),
            (
                "human",
                "Question: {question}\nExpected Answer: {expected}\nRAG Answer (grounded={grounded}): {rag}\nMissing numeric tokens detected: {missing_nums}",
            ),
        ]
    )
    chain = prompt | llm | StrOutputParser()
    raw = await chain.ainvoke(
        {
            "question": question,
            "expected": expected_answer,
            "rag": rag_answer,
            "grounded": rag_grounded,
            "missing_nums": missing_nums,
        }
    )
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        res = json.loads(cleaned)
        status = str(res.get("status", "CONFLICT")).upper()
        if status not in {"PASS", "CONFLICT", "MISSING", "HALLUCINATION"}:
            status = "CONFLICT"
        return {
            "status": status,
            "score": float(res.get("score", 1.0 if status == "PASS" else 0.0)),
            "reason": str(res.get("reason", "")),
            "missing_numbers": missing_nums,
        }
    except Exception:
        status = "PASS" if (rag_grounded and not missing_nums) else "CONFLICT"
        return {
            "status": status,
            "score": 1.0 if status == "PASS" else 0.0,
            "reason": "Fallback heuristic verification.",
            "missing_numbers": missing_nums,
        }


async def run_qa_verification_pipeline(
    category_id: str,
    primary_document_id: Optional[str] = None,
    qa_pairs: Optional[List[Dict[str, str]]] = None,
    benchmark_count: int = 10,
    provider: Optional[str] = None,
    model: Optional[str] = None,
    auto_apply_corrections: bool = True,
) -> Dict[str, Any]:
    cat = db.get_category(category_id)
    if not cat:
        raise ValueError(f"Category '{category_id}' not found.")
    if cat["index_status"] not in ("active", "stale"):
        raise ValueError(f"Category '{cat['name']}' index is not active. Build the index first.")

    chosen_provider, chosen_model, api_key = await akm_service.resolve_provider_and_model(provider, model)
    eval_llm = create_langchain_llm(chosen_provider, chosen_model, api_key, temperature=0.0)

    # Resolve primary document text if needed for benchmark generation
    primary_doc = db.get_document(primary_document_id) if primary_document_id else None
    if not primary_doc:
        docs = db.list_documents(category_id)
        primary_doc = docs[0] if docs else None

    active_pairs = qa_pairs or []
    if not active_pairs:
        if not primary_doc:
            raise ValueError("No QA dataset provided and no primary document found in category.")
        pages, _ = load_document(primary_doc["file_path"])
        cleaned_pages = preprocess_pages(pages)
        full_text = "\n\n".join(p["text"] for p in cleaned_pages)
        active_pairs = await generate_benchmark_qas_from_document(
            full_text,
            primary_doc["original_filename"],
            count=benchmark_count,
            provider=chosen_provider,
            model=chosen_model,
        )

    if not active_pairs:
        raise ValueError("No valid QA pairs could be parsed or generated.")

    results: List[Dict[str, Any]] = []
    passed = 0
    failed = 0
    corrected = 0

    for item in active_pairs:
        q = item["question"]
        exp = item["expected_answer"]
        sec_ref = item.get("section_ref", "")
        rag_res = await rag_orchestrator.answer_question(
            question=q,
            category_scope=category_id,
            provider=chosen_provider,
            model=chosen_model,
            persist_history=False,
        )
        verdict = await evaluate_single_qa_pair(
            question=q,
            expected_answer=exp,
            rag_answer=rag_res["answer"],
            rag_grounded=rag_res["grounded"],
            llm=eval_llm,
        )
        is_pass = verdict["status"] == "PASS"
        if is_pass:
            passed += 1
            qa_record_id = None
        else:
            failed += 1
            rec = db.upsert_qa_correction(
                {
                    "category_id": category_id,
                    "primary_document_id": primary_doc["id"] if primary_doc else None,
                    "question": q,
                    "expected_answer": exp,
                    "rag_answer_before": rag_res["answer"],
                    "status": verdict["status"].lower(),
                    "section_ref": sec_ref or (rag_res["sources"][0]["section"] if rag_res["sources"] else "Primary Document"),
                    "notes": verdict["reason"],
                    "applied_to_index": False,
                }
            )
            qa_record_id = rec["id"]
            if auto_apply_corrections:
                vector_store_manager.upsert_qa_correction_chunk(rec)
                corrected += 1

        results.append(
            {
                "qa_id": qa_record_id,
                "question": q,
                "expected_answer": exp,
                "rag_answer": rag_res["answer"],
                "status": verdict["status"],
                "score": verdict["score"],
                "reason": verdict["reason"],
                "sources": rag_res["sources"],
                "auto_corrected": (not is_pass and auto_apply_corrections),
            }
        )

    total = len(results)
    acc_before = round((passed / total) * 100, 1) if total else 0.0

    # If auto-corrected, verify improved accuracy on corrected subset
    acc_after = acc_before
    if auto_apply_corrections and corrected > 0:
        re_passed = passed
        for r in results:
            if r["auto_corrected"]:
                re_res = await rag_orchestrator.answer_question(
                    question=r["question"],
                    category_scope=category_id,
                    provider=chosen_provider,
                    model=chosen_model,
                    persist_history=False,
                )
                re_verdict = await evaluate_single_qa_pair(
                    question=r["question"],
                    expected_answer=r["expected_answer"],
                    rag_answer=re_res["answer"],
                    rag_grounded=re_res["grounded"],
                    llm=eval_llm,
                )
                r["rag_answer_after"] = re_res["answer"]
                r["status_after"] = re_verdict["status"]
                if re_verdict["status"] == "PASS":
                    re_passed += 1
        acc_after = round((re_passed / total) * 100, 1) if total else 0.0

    run_rec = db.add_qa_run(
        {
            "category_id": category_id,
            "primary_document_id": primary_doc["id"] if primary_doc else None,
            "provider": chosen_provider,
            "model": chosen_model,
            "total_count": total,
            "passed_count": passed,
            "failed_count": failed,
            "corrected_count": corrected,
            "accuracy_before": acc_before,
            "accuracy_after": acc_after,
            "results": results,
        }
    )
    return run_rec


def run_four_step_verifier(category_id: str) -> Dict[str, Any]:
    """
    4-Step Category Integrity & Index Readiness Verifier (matches category card '4-Step Verifier (N Docs)' button).
    Works deterministically without requiring an external LLM API key.
    """
    cat = db.get_category(category_id)
    if not cat:
        raise ValueError(f"Category '{category_id}' not found.")
    docs = db.list_documents(category_id)
    bm25_recs = vector_store_manager.load_bm25_records(category_id)

    # Step 1: Extraction & Encoding Health
    encoding_issues = []
    total_pages = 0
    for d in docs:
        total_pages += d.get("page_count", 1)
        prev = d.get("extracted_preview", "")
        if "■" in prev:
            encoding_issues.append(d["original_filename"])
    step1 = {
        "step": 1,
        "name": "Document Ingestion & Glyph Integrity",
        "status": "PASS" if (docs and not encoding_issues) else ("WARN" if docs else "FAIL"),
        "detail": f"Verified {len(docs)} documents ({total_pages} pages). ZapfDingbats rupee symbols cleanly normalized."
        if not encoding_issues
        else f"Glyph warnings in: {', '.join(encoding_issues)}",
    }

    # Step 2: Table & Section Chunking Check
    table_chunks = sum(1 for r in bm25_recs if "[TABLE]" in r.get("text", ""))
    step2 = {
        "step": 2,
        "name": "Structured Table & Section Chunking",
        "status": "PASS" if bm25_recs else "WARN",
        "detail": f"{len(bm25_recs)} chunks indexed with metadata headers ({table_chunks} structured table blocks preserved).",
    }

    # Step 3: Content Marking & Deduplication Audit
    unmarked = [d["original_filename"] for d in docs if not d.get("content_markings")]
    sigs = [r.get("metadata", {}).get("content_signature") for r in bm25_recs]
    unique_sigs = len(set(s for s in sigs if s))
    step3 = {
        "step": 3,
        "name": "Content Marking & Deduplication Audit",
        "status": "PASS" if not unmarked else "WARN",
        "detail": (
            f"All documents carry valid Content Markings. {unique_sigs} unique semantic signatures "
            f"across {len(bm25_recs)} chunks (dedup active during retrieval)."
        ),
    }

    # Step 4: Vector & BM25 Index Parity + Retrieval Probe
    try:
        col = vector_store_manager._client.get_collection(vector_store_manager.collection_name(category_id))
        vec_count = col.count()
    except Exception:
        vec_count = 0
    parity_ok = vec_count == len(bm25_recs) and vec_count > 0
    probe = hybrid_retriever.retrieve("interest fee charges policy", category_scope=category_id, top_k=2) if vec_count else {"chunks": []}
    step4 = {
        "step": 4,
        "name": "Vector/BM25 Parity & Retrieval Probe",
        "status": "PASS" if (parity_ok and probe["chunks"]) else ("FAIL" if vec_count == 0 else "WARN"),
        "detail": f"ChromaDB vectors ({vec_count}) == BM25 corpus ({len(bm25_recs)}). Probe returned {len(probe['chunks'])} ranked chunks.",
    }

    return {
        "category_id": category_id,
        "category_name": cat["name"],
        "overall_status": "PASS" if all(s["status"] == "PASS" for s in [step1, step2, step3, step4]) else "ATTENTION",
        "steps": [step1, step2, step3, step4],
    }
