import io
import json
import shutil
import uuid
import zipfile
from pathlib import Path
from typing import List, Optional

from fastapi import APIRouter, Body, Depends, File, Form, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse

from app.config import settings
from app.database import db
from app.schemas.models import CategoryCreateRequest, CategoryUpdateRequest, DocumentMarkingsUpdate
from app.services.auth_service import get_optional_user, require_admin_user
from app.services.document_loader import compute_sha256, load_document
from app.services.preprocessing import preprocess_pages
from app.services.qa_verifier import run_four_step_verifier
from app.services.rag_orchestrator import apply_redaction_rules
from app.services.retriever import hybrid_retriever
from app.services.seed_service import DEFAULT_REDACTION_RULES
from app.services.vector_store import vector_store_manager

router = APIRouter(prefix="/api/categories", tags=["Knowledge Base & Categories"])

ALLOWED_EXTENSIONS = {".pdf", ".md", ".markdown", ".txt", ".docx", ".csv", ".json"}
ALLOWED_MARKINGS = {"General", "Intelligent (AI Generated)", "Supervised (Human Authorized)"}


@router.get("")
def list_categories(user: Optional[dict] = Depends(get_optional_user)):
    role = user.get("role", "basic") if user else "basic"
    cats = db.list_categories()
    if role == "admin":
        return {"categories": cats}
    visible = [c for c in cats if hybrid_retriever._role_can_access(c, role)]
    return {"categories": visible}


@router.post("")
def create_category(req: CategoryCreateRequest, _admin: dict = Depends(require_admin_user)):
    if db.get_category_by_name_or_slug(req.name):
        raise HTTPException(status_code=409, detail=f"Category '{req.name}' already exists.")
    vis = req.visibility if req.visibility in ("public", "private") else "public"
    cat = db.create_category(
        {
            "name": req.name,
            "description": req.description,
            "visibility": vis,
            "visible_business": False if vis == "private" else req.visible_business,
            "visible_basic": False if vis == "private" else req.visible_basic,
            "auto_update_index": req.auto_update_index,
            "default_persona_id": req.default_persona_id,
            "compliance_profile_id": req.compliance_profile_id,
            "redaction_rules": DEFAULT_REDACTION_RULES[:3],
        }
    )
    return {"category": cat}


@router.patch("/{category_id}")
def update_category(category_id: str, req: CategoryUpdateRequest, _admin: dict = Depends(require_admin_user)):
    if not db.get_category(category_id):
        raise HTTPException(status_code=404, detail="Category not found.")
    updates = {k: v for k, v in req.model_dump().items() if v is not None}
    updated = db.update_category(category_id, updates)
    return {"category": updated}


@router.delete("/{category_id}")
def delete_category(category_id: str, _admin: dict = Depends(require_admin_user)):
    """Delete index first, remove files on disk, and delete category metadata."""
    cat = db.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    vector_store_manager.delete_index(category_id)
    cat_dir = Path(settings.UPLOAD_DIR) / category_id
    if cat_dir.exists():
        shutil.rmtree(cat_dir, ignore_errors=True)
    db.delete_category(category_id)
    return {"deleted": True, "category_id": category_id, "index_deleted": True}


@router.post("/upload")
async def upload_documents(
    category_id: Optional[str] = Form(default=None),
    new_category_name: Optional[str] = Form(default=None),
    new_category_visibility: str = Form(default="public"),
    content_markings: str = Form(...),
    auto_index: Optional[bool] = Form(default=None),
    files: List[UploadFile] = File(...),
    _admin: dict = Depends(require_admin_user),
):
    """
    Upload documents (.pdf, .md, .txt, .docx, .csv, .json) to an existing or newly created category.
    Lifecycle:
    - First document in a category ALWAYS triggers Build Index automatically.
    - Subsequent uploads run Update Index automatically if auto_update_index is enabled, or mark pending for manual Update Index.
    """
    try:
        markings_list = json.loads(content_markings)
        if not isinstance(markings_list, list):
            markings_list = [str(content_markings)]
    except Exception:
        markings_list = [m.strip() for m in content_markings.split(",") if m.strip()]

    markings_list = [m for m in markings_list if m in ALLOWED_MARKINGS]
    if not markings_list:
        raise HTTPException(
            status_code=400,
            detail="Select at least one Content Marking (General, Intelligent (AI Generated), or Supervised (Human Authorized)).",
        )

    if not files:
        raise HTTPException(status_code=400, detail="Please choose at least one file to upload.")

    # Resolve or create category
    cat = None
    is_new_category = False
    if new_category_name and new_category_name.strip():
        existing = db.get_category_by_name_or_slug(new_category_name.strip())
        if existing:
            cat = existing
        else:
            vis = new_category_visibility if new_category_visibility in ("public", "private") else "public"
            cat = db.create_category(
                {
                    "name": new_category_name.strip(),
                    "visibility": vis,
                    "visible_business": vis == "public",
                    "visible_basic": vis == "public",
                    "auto_update_index": True,
                    "redaction_rules": DEFAULT_REDACTION_RULES[:3],
                }
            )
            is_new_category = True
    elif category_id:
        cat = db.get_category(category_id)
        if not cat:
            raise HTTPException(status_code=404, detail="Selected category not found.")
    else:
        raise HTTPException(status_code=400, detail="Select an existing category or provide a new category name.")

    was_first_doc_batch = cat["doc_count"] == 0 or cat["index_status"] == "not_built"
    cat_dir = Path(settings.UPLOAD_DIR) / cat["id"]
    cat_dir.mkdir(parents=True, exist_ok=True)

    uploaded_docs = []
    for f in files:
        orig_name = Path(f.filename or "document.txt").name
        ext = Path(orig_name).suffix.lower()
        if ext not in ALLOWED_EXTENSIONS:
            raise HTTPException(
                status_code=400,
                detail=f"Unsupported file '{orig_name}'. Allowed: {', '.join(sorted(ALLOWED_EXTENSIONS))}",
            )
        safe_name = f"{uuid.uuid4().hex[:8]}_{orig_name}"
        dest = cat_dir / safe_name
        raw_bytes = await f.read()
        dest.write_bytes(raw_bytes)

        # Quick validation extract
        try:
            pages, meta = load_document(str(dest))
            cleaned = preprocess_pages(pages)
            preview = "\n\n".join(p["text"] for p in cleaned[:2])[:1500]
        except Exception as exc:
            dest.unlink(missing_ok=True)
            raise HTTPException(status_code=400, detail=f"Failed to parse '{orig_name}': {exc}")

        doc_rec = db.add_document(
            {
                "category_id": cat["id"],
                "filename": safe_name,
                "original_filename": orig_name,
                "file_path": str(dest),
                "file_ext": ext,
                "file_size": len(raw_bytes),
                "sha256": compute_sha256(dest),
                "content_markings": markings_list,
                "page_count": meta.get("page_count", len(pages)),
                "index_status": "pending",
                "doc_metadata": meta,
                "extracted_preview": preview,
            }
        )
        uploaded_docs.append(doc_rec)

    index_result = None
    should_auto_update = cat["auto_update_index"] if auto_index is None else auto_index
    if was_first_doc_batch:
        # Mandatory rule: always Build Index for first RAG doc after creating category
        index_result = vector_store_manager.build_index(cat["id"])
    elif should_auto_update:
        index_result = vector_store_manager.update_index(cat["id"])
    else:
        db.update_category(cat["id"], {"index_status": "stale"})
        index_result = {"action": "pending_manual_update", "index_status": "stale"}

    return {
        "category": db.get_category(cat["id"]),
        "is_new_category": is_new_category,
        "uploaded_documents": uploaded_docs,
        "index_action": index_result,
    }


@router.get("/{category_id}/files")
def list_category_files(category_id: str):
    cat = db.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    return {"category": cat, "files": db.list_documents(category_id)}


@router.get("/{category_id}/chunks")
def list_category_chunks(
    category_id: str,
    doc_id: Optional[str] = None,
    q: Optional[str] = None,
    limit: int = 200,
):
    cat = db.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    records = vector_store_manager.load_bm25_records(category_id)
    filtered = []
    q_low = (q or "").strip().lower()
    for idx, r in enumerate(records, 1):
        meta = r.get("metadata") or {}
        if doc_id and meta.get("document_id") != doc_id:
            continue
        text = r.get("text", "")
        if q_low and q_low not in text.lower() and q_low not in str(meta.get("section", "")).lower():
            continue
        filtered.append(
            {
                "index": idx,
                "chunk_id": r.get("id"),
                "text": text,
                "document_id": meta.get("document_id"),
                "filename": meta.get("filename"),
                "page": meta.get("page"),
                "section": meta.get("section"),
                "clause_codes": meta.get("clause_codes", ""),
                "content_markings": meta.get("content_markings", "General"),
                "source_type": meta.get("source_type", "document"),
            }
        )
    return {
        "category": cat,
        "total_chunks": len(filtered),
        "chunks": filtered[: max(1, min(limit, 500))],
    }


@router.get("/{category_id}/files/{doc_id}/download")
def download_category_file(category_id: str, doc_id: str):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    path = Path(doc["file_path"])
    if not path.exists():
        raise HTTPException(status_code=404, detail="File missing on disk.")
    return FileResponse(path=str(path), filename=doc["original_filename"])


@router.patch("/{category_id}/files/{doc_id}")
def update_file_markings(
    category_id: str, doc_id: str, req: DocumentMarkingsUpdate, _admin: dict = Depends(require_admin_user)
):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    valid = [m for m in req.content_markings if m in ALLOWED_MARKINGS]
    if not valid:
        raise HTTPException(status_code=400, detail="At least one valid content marking is required.")
    db.update_document(doc_id, {"content_markings": valid, "index_status": "pending"})
    cat = db.get_category(category_id)
    if cat and cat["auto_update_index"]:
        vector_store_manager.update_index(category_id)
    elif cat and cat["index_status"] == "active":
        db.update_category(category_id, {"index_status": "stale"})
    return {"document": db.get_document(doc_id), "category": db.get_category(category_id)}


@router.get("/{category_id}/files/{doc_id}/raw-text")
def get_file_raw_text(category_id: str, doc_id: str):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    meta = doc.get("doc_metadata") or {}
    raw_override = meta.get("raw_text_override")
    if isinstance(raw_override, str) and raw_override.strip():
        text = raw_override
    else:
        pages, _ = load_document(doc["file_path"])
        cleaned = preprocess_pages(pages)
        text = "\n\n".join(f"--- Page {p['page']} ---\n{p['text']}" for p in cleaned)
    return {
        "doc_id": doc_id,
        "filename": doc["original_filename"],
        "text": text,
        "is_overridden": bool(raw_override),
        "ai_exceptions": meta.get("ai_exceptions", []),
    }


@router.put("/{category_id}/files/{doc_id}/raw-text")
def update_file_raw_text(
    category_id: str, doc_id: str, payload: dict = Body(...), _admin: dict = Depends(require_admin_user)
):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    new_text = str(payload.get("text", "")).strip()
    if not new_text:
        raise HTTPException(status_code=400, detail="Raw text cannot be empty.")
    meta = {**(doc.get("doc_metadata") or {}), "raw_text_override": new_text}
    db.update_document(
        doc_id,
        {"doc_metadata": meta, "extracted_preview": new_text[:1500], "index_status": "pending"},
    )
    cat = db.get_category(category_id)
    if cat and cat["auto_update_index"]:
        vector_store_manager.update_index(category_id)
    elif cat and cat["index_status"] == "active":
        db.update_category(category_id, {"index_status": "stale"})
    return {"document": db.get_document(doc_id), "category": db.get_category(category_id)}


@router.post("/{category_id}/files/{doc_id}/redact")
def redact_file_text(
    category_id: str, doc_id: str, payload: dict = Body(default={}), _admin: dict = Depends(require_admin_user)
):
    cat = db.get_category(category_id)
    doc = db.get_document(doc_id)
    if not cat or not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document or category not found.")

    meta = doc.get("doc_metadata") or {}
    if isinstance(meta.get("raw_text_override"), str) and meta["raw_text_override"].strip():
        source_text = meta["raw_text_override"]
    else:
        pages, _ = load_document(doc["file_path"])
        cleaned = preprocess_pages(pages)
        source_text = "\n\n".join(p["text"] for p in cleaned)

    rules = list(cat.get("redaction_rules") or [])
    custom_phrase = str(payload.get("custom_phrase", "")).strip()
    if custom_phrase:
        import re as _re
        rules.append(
            {
                "name": "Custom Phrase",
                "pattern": _re.escape(custom_phrase),
                "replacement": str(payload.get("replacement", "[REDACTED]")),
                "enabled": True,
            }
        )

    redacted_text, applied = apply_redaction_rules(source_text, rules)
    new_meta = {**meta, "raw_text_override": redacted_text}
    db.update_document(
        doc_id,
        {"doc_metadata": new_meta, "extracted_preview": redacted_text[:1500], "index_status": "pending"},
    )
    if cat["auto_update_index"]:
        vector_store_manager.update_index(category_id)
    elif cat["index_status"] == "active":
        db.update_category(category_id, {"index_status": "stale"})
    return {
        "document": db.get_document(doc_id),
        "category": db.get_category(category_id),
        "redactions_applied": applied,
    }


@router.put("/{category_id}/files/{doc_id}/exceptions")
def update_file_ai_exceptions(
    category_id: str, doc_id: str, payload: dict = Body(...), _admin: dict = Depends(require_admin_user)
):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    exceptions = [str(x).strip() for x in (payload.get("exceptions") or []) if str(x).strip()]
    meta = {**(doc.get("doc_metadata") or {}), "ai_exceptions": exceptions}
    db.update_document(doc_id, {"doc_metadata": meta, "index_status": "pending"})
    cat = db.get_category(category_id)
    if cat and cat["auto_update_index"]:
        vector_store_manager.update_index(category_id)
    elif cat and cat["index_status"] == "active":
        db.update_category(category_id, {"index_status": "stale"})
    return {"document": db.get_document(doc_id), "category": db.get_category(category_id)}


@router.delete("/{category_id}/files/{doc_id}")
def delete_category_file(category_id: str, doc_id: str, _admin: dict = Depends(require_admin_user)):
    doc = db.get_document(doc_id)
    if not doc or doc["category_id"] != category_id:
        raise HTTPException(status_code=404, detail="Document not found.")
    vector_store_manager.remove_document_from_index(category_id, doc_id)
    Path(doc["file_path"]).unlink(missing_ok=True)
    db.delete_document(doc_id)
    remaining = db.list_documents(category_id)
    if not remaining:
        vector_store_manager.delete_index(category_id)
        db.update_category(category_id, {"index_status": "not_built"})
    return {"deleted": True, "category": db.get_category(category_id)}


@router.post("/{category_id}/build-index")
def build_category_index(category_id: str, _admin: dict = Depends(require_admin_user)):
    try:
        res = vector_store_manager.build_index(category_id)
        return {"result": res, "category": db.get_category(category_id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/{category_id}/update-index")
def update_category_index(category_id: str, _admin: dict = Depends(require_admin_user)):
    try:
        res = vector_store_manager.update_index(category_id)
        return {"result": res, "category": db.get_category(category_id)}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.delete("/{category_id}/index")
def delete_category_index(category_id: str, _admin: dict = Depends(require_admin_user)):
    if not db.get_category(category_id):
        raise HTTPException(status_code=404, detail="Category not found.")
    res = vector_store_manager.delete_index(category_id)
    return {"result": res, "category": db.get_category(category_id)}


@router.post("/{category_id}/verify")
def verify_category_four_step(category_id: str, _admin: dict = Depends(require_admin_user)):
    try:
        return run_four_step_verifier(category_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{category_id}/backup")
def download_category_backup(category_id: str, _admin: dict = Depends(require_admin_user)):
    cat = db.get_category(category_id)
    if not cat:
        raise HTTPException(status_code=404, detail="Category not found.")
    docs = db.list_documents(category_id)
    qas = db.list_qa_corrections(category_id)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("category_metadata.json", json.dumps(cat, indent=2))
        zf.writestr("documents_manifest.json", json.dumps(docs, indent=2))
        zf.writestr("qa_corrections.json", json.dumps(qas, indent=2))
        for d in docs:
            fp = Path(d["file_path"])
            if fp.exists():
                zf.write(str(fp), arcname=f"files/{d['original_filename']}")
    buf.seek(0)
    filename = f"{cat['slug']}_backup.zip"
    return StreamingResponse(
        buf,
        media_type="application/zip",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
