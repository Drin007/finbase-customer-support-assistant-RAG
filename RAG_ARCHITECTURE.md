# RAG Architecture — FinBase RAG Studio

FinBase RAG Studio implements a **zero-hallucination, governance-aware Retrieval-Augmented Generation (RAG)** pipeline orchestrated with **LangChain**, **ChromaDB**, **BM25**, and **FastAPI**.

**Live URLs:**
- **Primary Live URL (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render URL:** https://finbase-customer-support-assistant-rag.onrender.com

---

## 1. End-to-End Architecture Overview

```mermaid
flowchart LR
    Docs["PDF / MD / TXT / DOCX / CSV / JSON"] --> Loader["Document Loader (PyMuPDF + pdfplumber + ZapfDingbats ₹ Fix)"]
    Loader --> Pre["Preprocessing (ToC Cleanup & Table Preservation)"]
    Pre --> Chunk["Structure-Aware LangChain Chunking + Content Signature"]
    Chunk --> Emb["Sentence-Transformers (all-MiniLM-L6-v2)"]
    Emb --> Vec["ChromaDB Vector Store (Per-Category)"]
    Chunk --> BM25["BM25 Lexical Index"]

    User["Query + Persona + Compliance + Role"] --> Guard["Prompt Injection Guard & LCEL Query Rewriter"]
    Guard --> Ret["Hybrid Dense + BM25 + RRF + Dedup + Relevance Gate"]
    Vec --> Ret
    BM25 --> Ret
    Ret -->|Score < 0.58| Abstain["Safe Grounded Abstention"]
    Ret -->|Grounded Context| LLM["LangChain Orchestrator (Gemini / Groq via AKM)"]
    LLM --> Audit["Numerical Grounding Audit + Compliance Redaction + Citations"]
    Audit --> UI["React UI (via Node.js Gateway)"]
```

---

## 2. Document Ingestion & Dataset-Specific Engineering

Implemented in `backend/app/services/document_loader.py`, `preprocessing.py`, and `chunking.py`:

1. **Multi-Format Parsing**: Supports `.pdf`, `.md`, `.txt`, `.docx`, `.csv`, and `.json`.
2. **Corrupted Rupee (`₹`) Glyph Repair**: Financial PDFs (`sample_1.pdf` – `sample_6.pdf`) encode `₹` using a `ZapfDingbats` fallback glyph that standard extractors misread as `I`, `n`, or `■`. The loader inspects PDF font spans at the glyph level and restores `₹` before numeric spans without corrupting surrounding English text.
3. **Header-Bound Table Extraction**: `pdfplumber` extracts rate slabs, fee schedules, and SLA tables as `[TABLE]` blocks with `Header: Value` rows so numeric values remain attached to their column labels across chunk boundaries.
4. **Preprocessing & Redaction**: Strips Table-of-Contents dot-leader noise while keeping policy sections, exclusions, and clauses intact. Supports PII masking (PAN, Aadhaar, payment cards, phone numbers, and custom regex rules) and per-document **AI Exceptions**.
5. **Structure-Aware Chunking & Content Marking**:
   - Uses LangChain `RecursiveCharacterTextSplitter` (`CHUNK_SIZE=850`, `CHUNK_OVERLAP=120`) combined with heading/section-aware segmentation.
   - Each chunk carries metadata: `category_id`, `doc_id`, `filename`, `page_number`, `section`, `content_marking` (`General`, `Intelligent (AI Generated)`, or `Supervised (Human Authorized)`), and a normalized `content_signature` for deduplication.

---

## 3. Index Lifecycle Governance

- **Build Index**: Automatically triggered when the first document is uploaded to a new category, or triggered manually (`POST /api/categories/{id}/build-index`).
- **Update Index**: Supports both automatic re-indexing on new uploads and manual re-indexing (`stale` → `active`) via `POST /api/categories/{id}/update-index`.
- **Delete Index**: Removes the category's ChromaDB collection and BM25 index while preserving uploaded source files.
- **Delete Category**: Cleans up the vector/BM25 indexes first, then deletes source files and SQLite metadata.

---

## 4. Hybrid Retrieval & Zero-Hallucination Grounding

Implemented in `backend/app/services/vector_store.py` and `retriever.py`:

1. **Prompt Injection Guard**: Screens incoming queries for jailbreak / instruction-override attempts before retrieval.
2. **Multi-Turn Query Rewriting**: Uses a LangChain LCEL chain with recent conversation history to rewrite ambiguous follow-up questions into standalone retrieval queries.
3. **Hybrid Dense + BM25 + RRF**:
   - **Dense Retrieval**: Cosine similarity search against the category's ChromaDB collection (`DENSE_WEIGHT=0.6`).
   - **Lexical Retrieval**: `rank-bm25` scoring for exact policy codes, numbers, and financial terms (`BM25_WEIGHT=0.4`).
   - **Reciprocal Rank Fusion (RRF)**: Merges dense and lexical rankings cleanly.
4. **Near-Duplicate Clone Suppression**: Deduplicates repetitive FAQ/clause templates using normalized `content_signature` so Top-K results cover diverse sections and tables.
5. **Calibrated Abstention Gate**: If the top calibrated semantic relevance score falls below `RELEVANCE_THRESHOLD` (`0.58`), the pipeline refuses to guess and returns a safe, grounded abstention message.

---

## 5. Reasoning, Persona, Compliance & Auditing

Implemented in `backend/app/services/rag_orchestrator.py`:

- **Persona Engine**: Injects tone and communication style (e.g., *FinBase Customer Support*, *Wealth Advisor*, *Compliance Auditor*) without overriding factual constraints.
- **Compliance Profile**: Enforces regulatory strictness, mandatory disclaimers, and output PII redaction.
- **Numerical Grounding Audit**: Cross-checks numbers, percentages, and `₹` amounts in the generated answer against the retrieved source chunks.
- **Deterministic Citation Binding**: Attaches exact source filenames, page numbers, content markings, and chunk snippets, alongside an inspectable **Reasoning & Orchestration Trace**.

---

## 6. QA Verifier & Human-in-the-Loop Conflict Corrector

Implemented in `backend/app/services/qa_verifier.py`:

- Evaluates uploaded or auto-generated `Q:/A:` benchmark pairs against the active RAG index, grading responses as `PASS`, `CONFLICT`, `MISSING`, or `HALLUCINATION`.
- Admins can submit or edit **Human-Authorized QA Corrections**, which are tagged `Supervised (Human Authorized)` and embedded directly into the category's ChromaDB + BM25 index so future queries learn immediately.
