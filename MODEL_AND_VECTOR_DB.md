# Model & Vector Database Details

This document describes the embedding model, vector store, lexical index, relational database, and dynamic LLM provider integration used in **FinBase RAG Studio**.

**Live URLs:**
- **Primary Live URL (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render URL:** https://finbase-customer-support-assistant-rag.onrender.com

---

## 1. Embedding Model

| Property | Value |
|---|---|
| **Model** | `sentence-transformers/all-MiniLM-L6-v2` |
| **Embedding Dimension** | 384 |
| **Execution Device** | `cpu` (configurable via `EMBEDDING_MODEL` / `EMBEDDING_DEVICE`) |
| **Normalization** | L2-normalized dense embeddings for cosine similarity |

The embedding model is loaded once as a singleton in `backend/app/services/embeddings.py` so document indexing and query embedding share warm in-memory weights without reload overhead.

---

## 2. Vector Database (ChromaDB)

| Property | Value |
|---|---|
| **Engine** | ChromaDB (`PersistentClient`) |
| **Storage Path** | `backend/vector_store/` (`VECTOR_DB_PATH`) |
| **Isolation Model** | One isolated collection per RAG category (`cat_<category_id>`) |
| **Distance Metric** | Cosine space (`hnsw:space: cosine`) |

### Stored Chunk Metadata
Each vector entry stores:
- `doc_id` — Parent document identifier
- `filename` — Original source file name
- `page_number` — Source PDF page (or `1` for non-paginated formats)
- `section` — Extracted heading or table label
- `content_marking` — `General`, `Intelligent (AI Generated)`, or `Supervised (Human Authorized)`
- `content_signature` — Normalized hash/signature used for duplicate suppression

---

## 3. Lexical Index (BM25)

| Property | Value |
|---|---|
| **Library** | `rank-bm25` (`BM25Okapi`) |
| **Caching** | In-memory per-category cache in `vector_store.py`, invalidated on index build, update, or delete |
| **Purpose** | Captures exact policy IDs, percentages, `₹` amounts, and domain keywords where pure dense embeddings can blur |

---

## 4. Relational Database (SQLite)

| Property | Value |
|---|---|
| **Engine** | SQLite 3 (`backend/data/finbase_rag.db`) |
| **Concurrency & Performance** | Persistent thread-safe connection (`check_same_thread=False` + `threading.RLock`), `WAL` journal mode, `synchronous=NORMAL`, `cache_size=-16000` |

### Core Tables
- `users` — Salted PBKDF2-HMAC-SHA256 (`120,000` iterations) credentials and RBAC roles (`admin`, `business`, `basic`).
- `categories` — Public/Private visibility flags, role access toggles, index status (`unindexed`, `active`, `stale`), assigned `persona_id`, and `compliance_id`.
- `documents` — File metadata, byte size, page count, chunk count, `content_marking`, `redaction_rules`, and `ai_exceptions`.
- `personas` & `compliance_profiles` — Tone instructions, regulatory disclaimers, and PII redaction policies.
- `chat_sessions` & `chat_messages` — Conversation history and grounding traces.
- `qa_corrections` & `qa_runs` — Human-authorized QA overrides and verification run reports.
- `app_settings` — Runtime retrieval hyperparameters and cached HMAC token secret.

---

## 5. Dynamic LLM Integration (AKM — Zero Hardcoding)

LLM providers and models are **never hardcoded** in the codebase (`backend/app/services/akm_service.py`):

| Provider | Integration | Live Model Discovery |
|---|---|---|
| **Google Gemini** | `langchain-google-genai` (`ChatGoogleGenerativeAI`) | Queries Gemini `/models` API live, filtering out non-chat/embedding/TTS/robotics models and prioritizing fast chat models (`gemini-*-flash*`). |
| **Groq** | `langchain-groq` (`ChatGroq`) | Queries Groq `/openai/v1/models` API live, filtering out non-chat models (`whisper`, `guard`, `prompt-guard`, `tts`, `safeguard`). |

API keys are stored either in `backend/.env` or in `backend/data/akm_secrets.json` (git-ignored) and can be added, rotated, or deleted dynamically in the **API Keys** UI tab.
