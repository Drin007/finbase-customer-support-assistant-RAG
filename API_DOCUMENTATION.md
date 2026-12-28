# API Documentation — FinBase RAG Studio

The FastAPI backend exposes REST endpoints under `/api/*`, automatically proxied by the Node.js gateway (`http://127.0.0.1:3000/api/*` in production or Vite in dev mode).

**Live URLs:**
- **Primary Live URL (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render URL:** https://finbase-customer-support-assistant-rag.onrender.com

Interactive OpenAPI / Swagger documentation is available locally at:
- `http://127.0.0.1:8000/docs`

---

## 1. Health & Root

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/` | Returns application name, status, and `/docs` path. |
| `GET` | `/api/health` | Health check (`{"status": "ok", "app": "FinBase RAG Studio"}`). |

---

## 2. Authentication & Authorization (`/api/auth`)

Protected endpoints accept `Authorization: Bearer <token>`.

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| `POST` | `/api/auth/login` | Public | Authenticate with `username` & `password`; returns bearer `access_token` and user profile/role. |
| `POST` | `/api/auth/register` | Public | Register a new user account (`basic` or `business` role). |
| `GET` | `/api/auth/me` | Bearer | Return the currently authenticated user's profile and role. |

---

## 3. Query with RAG & Chat Sessions (`/api/chat`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/chat` | Returns chat service status and active session metadata. |
| `POST` | `/api/chat` | Executes the full RAG pipeline (`query`, `category_id`, `session_id`, `role`, optional `persona_id`, `compliance_id`, `provider`, `model`) and returns grounded answer, citations, confidence, and orchestration trace. |
| `POST` | `/api/chat/retrieve-preview` | Runs hybrid retrieval + RRF without calling the LLM; returns ranked chunks and scores. |
| `GET` | `/api/chat/sessions/{session_id}` | Fetch conversation messages for a session. |
| `DELETE` | `/api/chat/sessions/{session_id}` | Clear/delete a conversation session. |

---

## 4. Knowledge Base, Files & Index Lifecycle (`/api/categories`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/categories` | List categories filtered by caller role/visibility, including document counts and index status. |
| `POST` | `/api/categories` | Create a new RAG category (Public/Private, access toggles, default persona/compliance). |
| `PATCH` | `/api/categories/{category_id}` | Update category visibility, role access, persona, or compliance profile. |
| `DELETE` | `/api/categories/{category_id}` | Delete category vector/BM25 index, uploaded files, and metadata. |
| `POST` | `/api/categories/upload` | Multipart upload of `.pdf`, `.md`, `.txt`, `.docx`, `.csv`, or `.json` files with content markings (`General`, `Intelligent (AI Generated)`, `Supervised (Human Authorized)`). Auto-builds index on first doc or updates/marks stale. |
| `GET` | `/api/categories/{category_id}/files` | List all files in a category with size, page count, chunk count, and markings. |
| `GET` | `/api/categories/{category_id}/chunks` | Inspect indexed chunks for a category. |
| `GET` | `/api/categories/{category_id}/files/{doc_id}/download` | Download the original uploaded file. |
| `PATCH` | `/api/categories/{category_id}/files/{doc_id}` | Update a document's content marking flags. |
| `GET` | `/api/categories/{category_id}/files/{doc_id}/raw-text` | Preview extracted document text. |
| `PUT` | `/api/categories/{category_id}/files/{doc_id}/raw-text` | Save edited raw text and mark index for update. |
| `POST` | `/api/categories/{category_id}/files/{doc_id}/redact` | Apply PII or custom regex redaction to a document. |
| `PUT` | `/api/categories/{category_id}/files/{doc_id}/exceptions` | Configure per-document AI exceptions. |
| `DELETE` | `/api/categories/{category_id}/files/{doc_id}` | Delete a single file from a category. |
| `POST` | `/api/categories/{category_id}/build-index` | Build ChromaDB + BM25 index for a category from scratch. |
| `POST` | `/api/categories/{category_id}/update-index` | Incrementally rebuild/sync index after edits or new uploads. |
| `DELETE` | `/api/categories/{category_id}/index` | Clear vector and BM25 indexes while keeping source files. |
| `POST` | `/api/categories/{category_id}/verify` | Run the 4-Step Category Verifier (files, text extraction, chunking, index integrity). |
| `GET` | `/api/categories/{category_id}/backup` | Download a `.zip` backup of category files and metadata. |

---

## 5. Personas, Compliance & Runtime Settings (`/api`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/personas` | List all configured AI personas. |
| `POST` | `/api/personas` | Create or update a persona tone/instruction profile. |
| `DELETE` | `/api/personas/{persona_id}` | Delete a custom persona. |
| `GET` | `/api/compliance` | List all compliance & redaction profiles. |
| `POST` | `/api/compliance` | Create or update a compliance profile. |
| `DELETE` | `/api/compliance/{profile_id}` | Delete a custom compliance profile. |
| `GET` | `/api/settings` | Read runtime RAG settings (`chunk_size`, `top_k`, `dense_weight`, `bm25_weight`, `relevance_threshold`). |
| `PATCH` | `/api/settings` | Update runtime RAG settings. |

---

## 6. API Key Manager & Live Model Discovery (`/api/akm`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/akm/status` | Return configured providers (masked keys, never plaintext) and active default provider/model. |
| `POST` | `/api/akm/keys` | Save and validate a Gemini or Groq API key. |
| `DELETE` | `/api/akm/keys/{provider}` | Remove a stored provider API key. |
| `GET` | `/api/akm/models/{provider}` | Fetch available chat models live from Gemini or Groq APIs. |
| `POST` | `/api/akm/defaults` | Set default provider and model. |

---

## 7. QA Verifier & Conflict Corrector (`/api/qa`)

| Method | Endpoint | Description |
|---|---|---|
| `POST` | `/api/qa/parse` | Parse uploaded `.json` / `.txt` or pasted `Q:/A:` pairs. |
| `POST` | `/api/qa/run` | Run automated QA verification against a target category (`PASS`, `CONFLICT`, `MISSING`, `HALLUCINATION`). |
| `GET` | `/api/qa/runs` | List past QA verification runs. |
| `GET` | `/api/qa/corrections` | List human-authorized QA corrections. |
| `POST` | `/api/qa/corrections` | Save a new human-authorized QA correction (`Supervised (Human Authorized)`). |
| `POST` | `/api/qa/corrections/{qa_id}/apply` | Embed and index the QA correction into ChromaDB + BM25. |
| `DELETE` | `/api/qa/corrections/{qa_id}` | Delete a QA correction entry. |

---

## 8. Evaluation & Observability (`/api/evaluation`)

| Method | Endpoint | Description |
|---|---|---|
| `GET` | `/api/evaluation/dataset` | Return the 26-question FinBase evaluation benchmark dataset. |
| `POST` | `/api/evaluation/run-retrieval` | Execute Precision@K, Recall@K, MRR, Keyword Coverage, and Abstention Accuracy benchmark. |
| `POST` | `/api/evaluation/run-e2e` | Run end-to-end LLM + retrieval evaluation. |
| `GET` | `/api/evaluation/observability` | Return live query latency, confidence scores, and usage telemetry. |
