# Environment Variable Documentation

All backend settings are managed through Pydantic Settings in `backend/app/config.py` and loaded from `backend/.env` (template at `backend/.env.example`). Node.js gateway settings are read from process environment variables in `server.js`.

**Live URLs:**
- **Primary Live URL (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render URL:** https://finbase-customer-support-assistant-rag.onrender.com

---

## 1. Backend Environment Variables (`backend/.env`)

### Application & CORS

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `"FinBase RAG Studio"` | Application title shown in FastAPI OpenAPI docs and health checks. |
| `APP_HOST` | `"0.0.0.0"` | Bind host for the Uvicorn/FastAPI server. |
| `APP_PORT` | `8000` | Port for the FastAPI backend server. |
| `ALLOWED_ORIGINS` | `"http://localhost:5173,http://127.0.0.1:5173,http://localhost:4173"` | Comma-separated list of allowed CORS origins. |

### Storage & Database Paths

Paths are resolved relative to `backend/` unless specified as absolute paths.

| Variable | Default | Description |
|---|---|---|
| `DATA_DIR` | `./data` | Base directory for runtime data files. |
| `UPLOAD_DIR` | `./data/uploads` | Directory where user-uploaded category documents are stored. |
| `SAMPLE_DIR` | `./data/samples` | Directory containing bundled sample documents (`sample_1.pdf` – `sample_6.pdf`). |
| `VECTOR_DB_PATH` | `./vector_store` | Persistent directory for ChromaDB per-category vector collections. |
| `SQLITE_DB_PATH` | `./data/finbase_rag.db` | SQLite database file storing categories, documents, users, chat sessions, personas, compliance profiles, and QA records. |
| `AKM_STORE_PATH` | `./data/akm_secrets.json` | Local JSON store for API keys managed via the UI API Key Manager (ignored by Git). |

### Embedding, Chunking & Hybrid Retrieval Tuning

These defaults can also be inspected and tuned at runtime from the **Evaluation & Metrics** tab (`PATCH /api/settings`).

| Variable | Default | Description |
|---|---|---|
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | HuggingFace / Sentence-Transformers model identifier used for dense embeddings. |
| `EMBEDDING_DEVICE` | `cpu` | PyTorch execution device (`cpu` recommended on macOS Apple Silicon to avoid MPS errors). |
| `CHUNK_SIZE` | `850` | Maximum character size per text chunk during LangChain splitting. |
| `CHUNK_OVERLAP` | `120` | Character overlap between consecutive chunks to preserve cross-boundary context. |
| `RETRIEVAL_TOP_K` | `5` | Number of final context chunks returned after hybrid fusion and deduplication. |
| `DENSE_WEIGHT` | `0.6` | Weight assigned to dense ChromaDB semantic similarity in hybrid retrieval. |
| `BM25_WEIGHT` | `0.4` | Weight assigned to BM25 lexical matching in hybrid retrieval. |
| `RELEVANCE_THRESHOLD` | `0.58` | Minimum semantic relevance score required to answer; queries below this threshold trigger safe grounded abstention. |

### Optional Initial LLM Keys & Defaults

API keys can be left empty in `.env` and configured at runtime via the **API Keys** tab.

| Variable | Default | Description |
|---|---|---|
| `GEMINI_API_KEY` | `""` | Optional Google Gemini API key loaded into AKM on startup. |
| `GROQ_API_KEY` | `""` | Optional Groq API key loaded into AKM on startup. |
| `DEFAULT_LLM_PROVIDER` | `""` | Optional default provider (`gemini` or `groq`). |
| `DEFAULT_LLM_MODEL` | `""` | Optional default model ID discovered from the selected provider. |

---

## 2. Node.js Gateway Environment Variables (`server.js`)

| Variable | Default | Description |
|---|---|---|
| `PORT` | `3000` | Public port for the Node.js gateway serving `frontend/dist` and proxying `/api/*`. |
| `BACKEND_PORT` | `8000` | Port where `server.js` spawns and proxies to the FastAPI Uvicorn process. |
| `BACKEND_HOST` | `127.0.0.1` | Hostname used by the Node.js proxy to reach FastAPI. |
| `VITE_PORT` | `5173` | Port used by the Vite dev server when running `npm run dev`. |

---

## 3. Example `.env` File

```dotenv
APP_NAME="FinBase RAG Studio"
APP_HOST=0.0.0.0
APP_PORT=8000
ALLOWED_ORIGINS=http://localhost:5173,http://127.0.0.1:5173

EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
EMBEDDING_DEVICE=cpu
CHUNK_SIZE=850
CHUNK_OVERLAP=120
RETRIEVAL_TOP_K=5
DENSE_WEIGHT=0.6
BM25_WEIGHT=0.4
RELEVANCE_THRESHOLD=0.58

GEMINI_API_KEY=your_gemini_key_here
GROQ_API_KEY=your_groq_key_here
```
