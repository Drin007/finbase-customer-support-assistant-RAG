from typing import Optional
from fastapi import APIRouter, Depends, HTTPException

from app.database import db
from app.schemas.models import ChatRequest, RetrievePreviewRequest
from app.services.auth_service import get_optional_user
from app.services.rag_orchestrator import rag_orchestrator
from app.services.retriever import hybrid_retriever

router = APIRouter(prefix="/api/chat", tags=["Query & Chat"])


def _effective_role(requested_role: str, user: Optional[dict]) -> str:
    if user and user.get("role") == "admin":
        return requested_role or "admin"
    if user:
        return user.get("role", "basic")
    return "basic"


@router.get("")
def chat_endpoint_info():
    return {
        "endpoint": "/api/chat",
        "method": "POST",
        "description": "Submit a JSON body with {'question': '...', 'category_scope': 'all_public'} to query the RAG pipeline.",
    }


@router.post("")
async def query_rag(req: ChatRequest, user: Optional[dict] = Depends(get_optional_user)):
    eff_role = _effective_role(req.user_role, user)
    try:
        return await rag_orchestrator.answer_question(
            question=req.question,
            category_scope=req.category_scope,
            session_id=req.conversation_id,
            persona_id=req.persona_id,
            compliance_profile_id=req.compliance_profile_id,
            user_role=eff_role,
            provider=req.provider,
            model=req.model,
            top_k=req.top_k,
            persist_history=True,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"RAG execution failed: {exc}")


@router.post("/retrieve-preview")
def retrieve_preview(req: RetrievePreviewRequest, user: Optional[dict] = Depends(get_optional_user)):
    """Run hybrid Dense + BM25 retrieval independently without calling the LLM."""
    eff_role = _effective_role(req.user_role, user)
    return hybrid_retriever.retrieve(
        query=req.query,
        category_scope=req.category_scope,
        user_role=eff_role,
        top_k=req.top_k,
    )


@router.get("/sessions/{session_id}")
def get_session_history(session_id: str):
    return {"session_id": session_id, "messages": db.get_chat_history(session_id, limit=50)}


@router.delete("/sessions/{session_id}")
def clear_session(session_id: str):
    db.clear_chat_session(session_id)
    return {"cleared": True, "session_id": session_id}
