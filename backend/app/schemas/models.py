from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=4000)
    category_scope: str = "all_public"
    conversation_id: Optional[str] = "default_session"
    persona_id: Optional[str] = None
    compliance_profile_id: Optional[str] = None
    user_role: str = "admin"
    provider: Optional[str] = None
    model: Optional[str] = None
    top_k: Optional[int] = Field(default=None, ge=1, le=20)


class RetrievePreviewRequest(BaseModel):
    query: str = Field(..., min_length=1)
    category_scope: str = "all_public"
    user_role: str = "admin"
    top_k: Optional[int] = Field(default=5, ge=1, le=20)


class CategoryCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    visibility: str = "public"
    visible_business: bool = True
    visible_basic: bool = True
    auto_update_index: bool = True
    default_persona_id: Optional[str] = None
    compliance_profile_id: Optional[str] = None


class CategoryUpdateRequest(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    visibility: Optional[str] = None
    visible_business: Optional[bool] = None
    visible_basic: Optional[bool] = None
    auto_update_index: Optional[bool] = None
    default_persona_id: Optional[str] = None
    compliance_profile_id: Optional[str] = None
    redaction_rules: Optional[List[Dict[str, Any]]] = None


class DocumentMarkingsUpdate(BaseModel):
    content_markings: List[str] = Field(..., min_length=1)


class PersonaUpsertRequest(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=120)
    role_title: str = Field(..., min_length=1, max_length=150)
    tone: str = Field(..., min_length=1, max_length=200)
    system_instructions: str = Field(..., min_length=1, max_length=3000)
    response_style: str = "structured"
    is_default: bool = False


class ComplianceUpsertRequest(BaseModel):
    id: Optional[str] = None
    name: str = Field(..., min_length=1, max_length=120)
    description: str = ""
    strictness: str = "strict"
    require_citations: bool = True
    block_speculation: bool = True
    mandatory_disclaimer: str = ""
    rules: List[str] = Field(default_factory=list)
    redaction_rules: List[Dict[str, Any]] = Field(default_factory=list)


class AKMKeyRequest(BaseModel):
    provider: str = Field(..., pattern="^(gemini|groq)$")
    api_key: str = Field(..., min_length=8)


class AKMDefaultsRequest(BaseModel):
    provider: str = Field(..., pattern="^(gemini|groq)$")
    model: str = Field(..., min_length=1)


class QAPairInput(BaseModel):
    question: str = Field(..., min_length=1)
    expected_answer: str = Field(..., min_length=1)
    section_ref: str = ""


class QAVerifyRunRequest(BaseModel):
    category_id: str
    primary_document_id: Optional[str] = None
    qa_pairs: Optional[List[QAPairInput]] = None
    raw_qa_text: Optional[str] = None
    benchmark_count: int = Field(default=10, ge=1, le=100)
    provider: Optional[str] = None
    model: Optional[str] = None
    auto_apply_corrections: bool = True


class QACorrectionUpsertRequest(BaseModel):
    id: Optional[str] = None
    category_id: str
    primary_document_id: Optional[str] = None
    question: str = Field(..., min_length=1)
    expected_answer: str = Field(..., min_length=1)
    section_ref: str = ""
    notes: str = ""
    apply_immediately: bool = True


class QAParseRequest(BaseModel):
    raw_text: str


class RuntimeSettingsUpdate(BaseModel):
    chunk_size: Optional[int] = Field(default=None, ge=200, le=3000)
    chunk_overlap: Optional[int] = Field(default=None, ge=0, le=600)
    retrieval_top_k: Optional[int] = Field(default=None, ge=1, le=20)
    dense_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    bm25_weight: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    relevance_threshold: Optional[float] = Field(default=None, ge=0.0, le=0.95)
