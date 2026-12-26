from fastapi import APIRouter, Depends, HTTPException

from app.config import settings
from app.database import db
from app.schemas.models import ComplianceUpsertRequest, PersonaUpsertRequest, RuntimeSettingsUpdate
from app.services.auth_service import require_admin_user

router = APIRouter(prefix="/api", tags=["Personas, Compliance & Settings"])


# ---------- Personas ----------
@router.get("/personas")
def list_personas():
    return {"personas": db.list_personas()}


@router.post("/personas")
def upsert_persona(req: PersonaUpsertRequest, _admin: dict = Depends(require_admin_user)):
    try:
        persona = db.upsert_persona(req.model_dump())
        return {"persona": persona}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to save persona: {exc}")


@router.delete("/personas/{persona_id}")
def delete_persona(persona_id: str, _admin: dict = Depends(require_admin_user)):
    if not db.delete_persona(persona_id):
        raise HTTPException(status_code=404, detail="Persona not found.")
    return {"deleted": True, "id": persona_id}


# ---------- Compliance Profiles ----------
@router.get("/compliance")
def list_compliance_profiles():
    return {"profiles": db.list_compliance_profiles()}


@router.post("/compliance")
def upsert_compliance_profile(req: ComplianceUpsertRequest, _admin: dict = Depends(require_admin_user)):
    try:
        profile = db.upsert_compliance_profile(req.model_dump())
        return {"profile": profile}
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to save compliance profile: {exc}")


@router.delete("/compliance/{profile_id}")
def delete_compliance_profile(profile_id: str, _admin: dict = Depends(require_admin_user)):
    if not db.delete_compliance_profile(profile_id):
        raise HTTPException(status_code=404, detail="Compliance profile not found.")
    return {"deleted": True, "id": profile_id}


# ---------- Runtime RAG Settings (Zero Hardcoding) ----------
@router.get("/settings")
def get_runtime_settings():
    return {
        "chunk_size": int(db.get_setting("chunk_size", settings.CHUNK_SIZE)),
        "chunk_overlap": int(db.get_setting("chunk_overlap", settings.CHUNK_OVERLAP)),
        "retrieval_top_k": int(db.get_setting("retrieval_top_k", settings.RETRIEVAL_TOP_K)),
        "dense_weight": float(db.get_setting("dense_weight", settings.DENSE_WEIGHT)),
        "bm25_weight": float(db.get_setting("bm25_weight", settings.BM25_WEIGHT)),
        "relevance_threshold": float(db.get_setting("relevance_threshold", settings.RELEVANCE_THRESHOLD)),
        "embedding_model": settings.EMBEDDING_MODEL,
    }


@router.patch("/settings")
def update_runtime_settings(req: RuntimeSettingsUpdate, _admin: dict = Depends(require_admin_user)):
    for k, v in req.model_dump().items():
        if v is not None:
            db.set_setting(k, v)
    return get_runtime_settings()
