# Setup Instructions — FinBase RAG Studio

This guide covers setting up, running, and testing **FinBase RAG Studio** locally on macOS or Linux.

## Live URLs

- **Primary Live URL (Cloudflare Tunnel):** https://tigers-shades-yield-outlets.trycloudflare.com/finbase/query
- **Render URL:** https://finbase-customer-support-assistant-rag.onrender.com

---

## 1. Prerequisites

| Requirement | Recommended Version | Notes |
|---|---|---|
| **Python** | 3.11+ (tested on 3.12) | Used for FastAPI, LangChain, ChromaDB, Sentence-Transformers |
| **Node.js** | 20+ & `npm` | Used for the React + Vite frontend and Node.js gateway (`server.js`) |
| **Git** | 2.30+ | Version control |

---

## 2. Backend Setup (Python + FastAPI)

1. Navigate to the backend directory and create/activate a virtual environment:
   ```bash
   cd backend
   python3 -m venv venv
   source venv/bin/activate
   ```
2. Install Python dependencies:
   ```bash
   pip install --upgrade pip
   pip install -r requirements.txt
   ```
3. Configure environment variables (optional — API keys can also be added from the **API Keys** tab in the UI):
   ```bash
   cp .env.example .env
   ```
   See [ENVIRONMENT_VARIABLES.md](./ENVIRONMENT_VARIABLES.md) for all configuration options.

> **macOS Apple Silicon Note:** `EMBEDDING_DEVICE` defaults to `cpu` in `backend/app/config.py` to avoid PyTorch MPS (`AGXMetal13_3`) runtime issues with `sentence-transformers/all-MiniLM-L6-v2`.

---

## 3. Frontend Setup (React + Vite)

1. Navigate to the frontend directory and install dependencies:
   ```bash
   cd ../frontend
   npm install
   ```
2. Build the production bundle (required before running `npm start` in unified gateway mode):
   ```bash
   npm run build
   ```

---

## 4. Running the Application

Run commands from the project root (`finbase-customer-support-assistant/`):

### Option A: Production Unified Mode (Recommended)
Starts the Python FastAPI backend on port `8000` and the Node.js gateway (`server.js`) on port `3000`, serving the built React app and proxying `/api/*` requests:
```bash
npm start
```
- **App URL:** `http://127.0.0.1:3000`
- **Backend Swagger Docs:** `http://127.0.0.1:8000/docs`

### Option B: Development Mode (Vite HMR + FastAPI)
Starts FastAPI (`:8000`) and Vite dev server (`:5173`) with hot module replacement:
```bash
npm run dev
```
- **Dev UI URL:** `http://localhost:5173`

> **Startup Seeding:** On first boot, FastAPI automatically seeds the 6 FinBase policy categories (`sample_1.pdf` – `sample_6.pdf`), default personas, compliance profiles, and builds their ChromaDB + BM25 indexes.

---

## 5. Default Demo Accounts & Roles

| Role | Username | Password | Permissions |
|---|---|---|---|
| **Admin** | `finbase_admin` | `Admin@123` | Full access: Knowledge Base, Index management, Personas, Compliance, AKM, QA Verifier, Evaluation |
| **Business User** | `finbase_business` | `Business@123` | Query public categories + categories marked *Visible to Business Users* |
| **Basic User** | `finbase_basic` | `Basic@123` | Query public categories + categories marked *Visible to Basic Users* |

You can also register new accounts via the **Sign Up** modal or `POST /api/auth/register`.

---

## 6. Configuring LLM API Keys

No LLM API keys or model names are hardcoded:
1. Open the **API Keys** tab in the UI (logged in as Admin), **or** set `GEMINI_API_KEY` / `GROQ_API_KEY` in `backend/.env`.
2. Add a valid **Gemini** or **Groq** key. The **API Key Manager (AKM)** automatically discovers available chat models live from the provider API.

---

## 7. Running Tests & Retrieval Benchmark

### Backend Integration & Unit Tests
```bash
npm run test:backend
```
Or directly:
```bash
cd backend
./venv/bin/pytest -v
```

### Retrieval Evaluation Suite (26 Queries)
```bash
cd backend
./venv/bin/python -m app.evaluation.evaluate
```
