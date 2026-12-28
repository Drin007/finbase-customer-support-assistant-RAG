# FinBase RAG Studio — AI-Powered FinTech Customer Support & Knowledge Governance Platform

A full-stack, zero-hallucination Retrieval-Augmented Generation (RAG) platform built with **React**, **Node.js**, **Python FastAPI**, **LangChain**, **ChromaDB**, **Sentence-Transformers**, and **BM25 Hybrid Retrieval** using the FinBase financial policy knowledge base (`sample_1.pdf` – `sample_6.pdf`).

## Live Deployment URLs

- **Live App (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render Deployment:** https://finbase-customer-support-assistant-rag.onrender.com *(Note: Render's free tier has a 512 MB RAM limit, which causes out-of-memory restarts when loading PyTorch, `all-MiniLM-L6-v2`, and ChromaDB; therefore the Cloudflare Tunnel URL is used for the active live deployment.)*

---

## 1. Key Capabilities

- **Multi-Category RAG Governance (`Knowledge Base`)**
  - Create **Public RAG** and **Private RAG** categories with role-based access toggles (`Visible to Business Users`, `Visible to Basic Users`).
  - **Content Marking / Type** tagging per document (`General`, `Intelligent (AI Generated)`, `Supervised (Human Authorized)`).
  - **Automatic & Manual Index Lifecycle**:
    - Automatically runs **Build Index** when the first document is added to a newly created category.
    - Supports **Auto-Update Index** or **Manual Update Index** (`stale` -> `active`) when additional documents are uploaded.
    - **Delete Index** clears ChromaDB vectors and BM25 lexical index while retaining source files; **Delete Category** deletes the index first, then purges files and metadata.
  - **View Files (`N`)**: Inspect uploaded `.pdf`, `.md`, `.txt`, `.docx`, `.csv`, `.json` documents, preview extracted text, edit content markings, download originals, or remove individual files.
  - **4-Step Verifier**, **Download Backup (`.zip`)**, and **Redaction Rulebook** (PII masking for PAN, Aadhaar, payment cards, phone numbers, plus custom regex rules).
- **LangChain Reasoning & Zero-Hallucination Orchestration (`Query with RAG`)**
  - Prompt-injection guardrails.
  - Multi-turn conversation memory with standalone follow-up query rewriting (`LangChain LCEL`).
  - **Hybrid Dense + BM25 Retrieval** with Reciprocal Rank Fusion (RRF), near-duplicate FAQ clone suppression, and calibrated semantic relevance abstention gating (`threshold = 0.58`).
  - **Persona Engine** & **Compliance Profile** injection controlling answer tone, regulatory strictness, mandatory disclaimers, and PII redaction without altering ground-truth facts.
  - **Numerical Grounding Audit** + deterministic backend source citation mapping + collapsible **Reasoning & Orchestration Trace**.
- **API Key Manager (`API Keys` / AKM)**
  - Zero hardcoded keys or static model lists.
  - Manage **Gemini** and **Groq** keys via `.env` or UI, with live model discovery directly from provider APIs.
- **Automated RAG QA Verifier & Conflict Corrector (`QA Verifier & Corrector`)**
  - Upload pre-made `.json` / `.txt` QA datasets, paste `Q:/A:` pairs, or auto-generate benchmark QAs from any primary document.
  - Grade RAG outputs (`PASS`, `CONFLICT`, `MISSING`, `HALLUCINATION`) and train the RAG index via **Human-Authorized QA Corrections** (`Supervised (Human Authorized)`) that are immediately embedded into ChromaDB + BM25.
- **Evaluation & Observability (`Evaluation & Metrics`)**
  - 26-question benchmark suite covering direct factual, numerical, conditional, comparison, multi-condition, exclusion, and out-of-scope unanswerable queries.
  - Built-in ablation comparison (`Dense Only` vs `Hybrid` vs `Hybrid + Deduplication`), runtime hyperparameter tuning, and live query latency/confidence telemetry.

---

## 2. System Architecture

```mermaid
flowchart LR
    Docs["PDF / MD / TXT / DOCX / CSV / JSON"] --> Loader["Document Loader (PyMuPDF + pdfplumber + ZapfDingbats ₹ Fix)"]
    Loader --> Pre["Preprocessing (Clean ToC Noise & Preserve Tables/Clauses)"]
    Pre --> Chunk["Structure-Aware LangChain Chunking + Content Signature"]
    Chunk --> Emb["Sentence-Transformers (all-MiniLM-L6-v2)"]
    Emb --> Vec["ChromaDB Vector Store (Per-Category)"]
    Chunk --> BM25["BM25 Lexical Index"]

    User["User Query + Persona + Compliance + Role"] --> Guard["Prompt Injection Guard & LCEL Query Rewriter"]
    Guard --> Ret["Hybrid Dense + BM25 Retriever + RRF + Dedup + Relevance Gate"]
    Vec --> Ret
    BM25 --> Ret
    Ret -->|Below Threshold| Abstain["Safe Grounded Abstention"]
    Ret -->|Grounded Context| LLM["LangChain Orchestrator (Gemini / Groq via AKM)"]
    LLM --> Audit["Numerical Grounding Audit + Compliance Redaction + Citation Binding"]
    Audit --> UI["React Frontend (Served via Node.js Gateway / Vite)"]
```

---

## 3. Dataset-Specific Engineering Decisions

Inspection of `sample_1.pdf` – `sample_6.pdf` revealed three critical real-world PDF challenges addressed directly in code:
1. **Corrupted Rupee (`₹`) Glyphs**: The PDFs encode `₹` using a `ZapfDingbats` fallback glyph extracted as `'I'` by PyMuPDF, `'n'` by `pdfplumber`, and `'■'` by raw extractors. `document_loader.py` inspects font spans at the glyph level (`ZapfDingbats` preceding numeric spans) to restore `₹` accurately without corrupting English words.
2. **Table Column Alignment**: Financial rate slabs, credit card fee matrices, and SLA tables are extracted via `pdfplumber` and serialized as `[TABLE]` header-bound `Key: Value` rows so numerical columns never detach from their labels during chunking.
3. **Repetitive Clause & FAQ Clones**: Sections 6–20 and FAQs `Q001`–`Q100` repeat near-identical templates with incrementing IDs (`WLTH-POL-001`..`100`). Cross-page heading segmentation + normalized `content_signature` deduplication ensures Top-K results remain diverse across core policy sections, tables, and FAQs.

---

## 4. Measured Retrieval & Ablation Benchmark Results (26 Queries)

Evaluated via `backend/app/evaluation/evaluate.py` across 24 answerable queries (covering all 6 FinBase PDFs) and 2 unanswerable out-of-scope queries:

| Configuration | Precision@K | Recall@K | MRR | Keyword Coverage | Abstention Accuracy |
|---|---:|---:|---:|---:|---:|
| Dense Only (No Dedup, K=4) | 94.8% | 95.8% | 0.958 | 85.8% | 100.0% |
| Hybrid Dense+BM25 (No Dedup, K=4) | 92.7% | 95.8% | 0.927 | 83.7% | 100.0% |
| Hybrid + Dedup (K=3) | 80.6% | **100.0%** | 0.944 | 94.4% | 100.0% |
| **Hybrid + Dedup (K=5, Production)** | 55.8% | **100.0%** | 0.944 | **96.5%** | **100.0%** |

---

## 5. Project Structure

```text
finbase-customer-support-assistant/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entrypoint + lifespan seeding
│   │   ├── config.py                # Pydantic Settings (.env)
│   │   ├── database.py              # SQLite persistence layer
│   │   ├── routes/                  # chat, categories, personas_compliance, akm, qa_verifier, evaluation
│   │   ├── services/                # document_loader, preprocessing, chunking, embeddings, vector_store, retriever, rag_orchestrator, akm_service, qa_verifier, seed_service
│   │   ├── schemas/                 # Pydantic request/response schemas
│   │   └── evaluation/              # test_questions.json & evaluate.py
│   ├── data/samples/                # FinBase sample_1.pdf .. sample_6.pdf
│   ├── tests/test_rag_pipeline.py   # Pytest integration & unit test suite
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── .env.example
├── frontend/                        # React + Vite frontend
│   ├── src/components/              # QueryRagTab, KnowledgeBaseTab, PersonaEngineTab, ComplianceTab, ApiKeysTab, QaVerifierTab, EvaluationTab, ModalDialog
│   ├── src/services/api.js
│   └── src/styles/app.css
├── server.js                        # Node.js gateway & dev/prod orchestrator
├── package.json
└── .gitignore
```

---

## 6. Setup & Running Locally

### Prerequisites
- Python 3.11+ (`backend/venv` already provisioned)
- Node.js 20+ & npm

### 1. Environment Configuration (Optional — keys can also be entered in the UI `API Keys` tab)
```bash
cp backend/.env.example backend/.env
# Optionally set GEMINI_API_KEY or GROQ_API_KEY inside backend/.env
```

### 2. Run Development Mode (Node.js + Vite + FastAPI)
```bash
npm run dev
```
- Frontend UI: `http://localhost:5173`
- FastAPI Backend & Swagger Docs: `http://127.0.0.1:8000/docs`

### 3. Run Production Unified Mode (Node.js Gateway serving built React + proxying `/api`)
```bash
npm run build:frontend
npm start
```
- Application URL: `http://127.0.0.1:3000`

### 4. Run Tests & Retrieval Evaluation
```bash
npm run test:backend
cd backend && ./venv/bin/python -m app.evaluation.evaluate
```
