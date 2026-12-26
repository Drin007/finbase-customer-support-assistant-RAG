from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.routes import akm, auth, categories, chat, evaluation, personas_compliance, qa_verifier
from app.services.seed_service import seed_initial_workspace


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings.ensure_directories()
    seed_initial_workspace(build_indexes=True)
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description=(
        "Enterprise Grounded RAG Platform with LangChain Reasoning & Orchestration, "
        "Hybrid Dense+BM25 Retrieval, Content Marking, Persona Engine, Compliance & Redaction, "
        "AKM Dynamic Model Discovery (Gemini/Groq), and Automated QA Verification & Correction."
    ),
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(auth.router)
app.include_router(chat.router)
app.include_router(categories.router)
app.include_router(personas_compliance.router)
app.include_router(akm.router)
app.include_router(qa_verifier.router)
app.include_router(evaluation.router)


@app.get("/")
def root():
    return {
        "name": settings.APP_NAME,
        "status": "running",
        "docs": "/docs",
    }


@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.APP_NAME}
