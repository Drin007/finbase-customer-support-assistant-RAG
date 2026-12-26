from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from app.database import db
from app.schemas.models import QACorrectionUpsertRequest, QAParseRequest, QAVerifyRunRequest
from app.services.auth_service import require_admin_user
from app.services.qa_verifier import parse_qa_dataset, run_qa_verification_pipeline
from app.services.vector_store import vector_store_manager

router = APIRouter(prefix="/api/qa", tags=["QA Verifier & Conflict Corrector"])


@router.post("/parse")
def parse_qa_text(req: QAParseRequest):
    pairs = parse_qa_dataset(req.raw_text)
    if not pairs:
        raise HTTPException(
            status_code=400,
            detail="Could not parse any Q&A pairs. Use JSON array [{question, expected_answer}] or 'Q: ...\\nA: ...' format.",
        )
    return {"count": len(pairs), "pairs": pairs}


@router.post("/run")
async def run_qa_verifier(req: QAVerifyRunRequest, _admin: dict = Depends(require_admin_user)):
    pairs = [p.model_dump() for p in req.qa_pairs] if req.qa_pairs else None
    if not pairs and req.raw_qa_text:
        pairs = parse_qa_dataset(req.raw_qa_text)
    try:
        run_res = await run_qa_verification_pipeline(
            category_id=req.category_id,
            primary_document_id=req.primary_document_id,
            qa_pairs=pairs,
            benchmark_count=req.benchmark_count,
            provider=req.provider,
            model=req.model,
            auto_apply_corrections=req.auto_apply_corrections,
        )
        return {"run": run_res}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"QA Verification pipeline failed: {exc}")


@router.get("/runs")
def list_qa_runs(category_id: Optional[str] = None):
    return {"runs": db.list_qa_runs(category_id)}


@router.get("/corrections")
def list_qa_corrections(category_id: Optional[str] = None):
    return {"corrections": db.list_qa_corrections(category_id)}


@router.post("/corrections")
def upsert_and_learn_qa_correction(req: QACorrectionUpsertRequest, _admin: dict = Depends(require_admin_user)):
    if not db.get_category(req.category_id):
        raise HTTPException(status_code=404, detail="Category not found.")
    rec = db.upsert_qa_correction(
        {
            "id": req.id,
            "category_id": req.category_id,
            "primary_document_id": req.primary_document_id,
            "question": req.question,
            "expected_answer": req.expected_answer,
            "section_ref": req.section_ref or "Human Verified Correction",
            "notes": req.notes,
            "status": "corrected",
            "applied_to_index": False,
        }
    )
    if req.apply_immediately:
        rec = vector_store_manager.upsert_qa_correction_chunk(rec)
    return {"correction": rec}


@router.post("/corrections/{qa_id}/apply")
def apply_existing_correction(qa_id: str, _admin: dict = Depends(require_admin_user)):
    items = [q for q in db.list_qa_corrections() if q["id"] == qa_id]
    if not items:
        raise HTTPException(status_code=404, detail="QA correction item not found.")
    updated = vector_store_manager.upsert_qa_correction_chunk(items[0])
    return {"correction": updated}


@router.delete("/corrections/{qa_id}")
def delete_qa_correction(qa_id: str, _admin: dict = Depends(require_admin_user)):
    items = [q for q in db.list_qa_corrections() if q["id"] == qa_id]
    if not items:
        raise HTTPException(status_code=404, detail="QA correction not found.")
    qa = items[0]
    cat_id = qa["category_id"]
    chunk_id = qa.get("chunk_id")
    if chunk_id:
        try:
            col = vector_store_manager._client.get_collection(vector_store_manager.collection_name(cat_id))
            col.delete(ids=[chunk_id])
            total = vector_store_manager._sync_bm25_from_chroma(cat_id)
            db.update_category(cat_id, {"chunk_count": total})
        except Exception:
            pass
    db.delete_qa_correction(qa_id)
    return {"deleted": True, "id": qa_id}
