import json
import sqlite3
import threading
import uuid
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.config import settings


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class Database:
    """SQLite persistence layer for categories, documents, personas, compliance, QA corrections, and chat history."""

    def __init__(self, db_path: Optional[str] = None):
        self.db_path = db_path or settings.SQLITE_DB_PATH
        Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(self.db_path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL;")
        self._conn.execute("PRAGMA synchronous=NORMAL;")
        self._conn.execute("PRAGMA temp_store=MEMORY;")
        self._conn.execute("PRAGMA foreign_keys=ON;")
        self._init_schema()

    @contextmanager
    def connection(self):
        with self._lock:
            try:
                yield self._conn
                self._conn.commit()
            except Exception:
                self._conn.rollback()
                raise

    def _init_schema(self) -> None:
        with self.connection() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS personas (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    role_title TEXT NOT NULL,
                    tone TEXT NOT NULL,
                    system_instructions TEXT NOT NULL,
                    response_style TEXT NOT NULL DEFAULT 'structured',
                    is_default INTEGER NOT NULL DEFAULT 0,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS compliance_profiles (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL,
                    strictness TEXT NOT NULL DEFAULT 'strict',
                    require_citations INTEGER NOT NULL DEFAULT 1,
                    block_speculation INTEGER NOT NULL DEFAULT 1,
                    mandatory_disclaimer TEXT NOT NULL DEFAULT '',
                    rules_json TEXT NOT NULL DEFAULT '[]',
                    redaction_rules_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS categories (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL UNIQUE,
                    slug TEXT NOT NULL UNIQUE,
                    description TEXT NOT NULL DEFAULT '',
                    visibility TEXT NOT NULL DEFAULT 'public',
                    visible_business INTEGER NOT NULL DEFAULT 1,
                    visible_basic INTEGER NOT NULL DEFAULT 1,
                    auto_update_index INTEGER NOT NULL DEFAULT 1,
                    index_status TEXT NOT NULL DEFAULT 'not_built',
                    index_built_at TEXT,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    default_persona_id TEXT,
                    compliance_profile_id TEXT,
                    redaction_rules_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (default_persona_id) REFERENCES personas(id) ON DELETE SET NULL,
                    FOREIGN KEY (compliance_profile_id) REFERENCES compliance_profiles(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS documents (
                    id TEXT PRIMARY KEY,
                    category_id TEXT NOT NULL,
                    filename TEXT NOT NULL,
                    original_filename TEXT NOT NULL,
                    file_path TEXT NOT NULL,
                    file_ext TEXT NOT NULL,
                    file_size INTEGER NOT NULL,
                    sha256 TEXT NOT NULL,
                    content_markings_json TEXT NOT NULL DEFAULT '["General"]',
                    page_count INTEGER NOT NULL DEFAULT 1,
                    chunk_count INTEGER NOT NULL DEFAULT 0,
                    index_status TEXT NOT NULL DEFAULT 'pending',
                    doc_metadata_json TEXT NOT NULL DEFAULT '{}',
                    extracted_preview TEXT NOT NULL DEFAULT '',
                    uploaded_at TEXT NOT NULL,
                    indexed_at TEXT,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS qa_corrections (
                    id TEXT PRIMARY KEY,
                    category_id TEXT NOT NULL,
                    primary_document_id TEXT,
                    question TEXT NOT NULL,
                    expected_answer TEXT NOT NULL,
                    rag_answer_before TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'pending',
                    section_ref TEXT NOT NULL DEFAULT '',
                    notes TEXT NOT NULL DEFAULT '',
                    applied_to_index INTEGER NOT NULL DEFAULT 0,
                    chunk_id TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE,
                    FOREIGN KEY (primary_document_id) REFERENCES documents(id) ON DELETE SET NULL
                );

                CREATE TABLE IF NOT EXISTS qa_runs (
                    id TEXT PRIMARY KEY,
                    category_id TEXT NOT NULL,
                    primary_document_id TEXT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    total_count INTEGER NOT NULL,
                    passed_count INTEGER NOT NULL,
                    failed_count INTEGER NOT NULL,
                    corrected_count INTEGER NOT NULL DEFAULT 0,
                    accuracy_before REAL NOT NULL,
                    accuracy_after REAL NOT NULL,
                    results_json TEXT NOT NULL DEFAULT '[]',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (category_id) REFERENCES categories(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS chat_sessions (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL DEFAULT 'New Conversation',
                    category_scope TEXT NOT NULL DEFAULT 'all_public',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS chat_messages (
                    id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    role TEXT NOT NULL,
                    content TEXT NOT NULL,
                    rewritten_query TEXT,
                    grounded INTEGER NOT NULL DEFAULT 1,
                    confidence REAL NOT NULL DEFAULT 0.0,
                    sources_json TEXT NOT NULL DEFAULT '[]',
                    reasoning_trace_json TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id) REFERENCES chat_sessions(id) ON DELETE CASCADE
                );

                CREATE TABLE IF NOT EXISTS query_logs (
                    id TEXT PRIMARY KEY,
                    session_id TEXT,
                    category_scope TEXT NOT NULL,
                    question TEXT NOT NULL,
                    provider TEXT,
                    model TEXT,
                    grounded INTEGER NOT NULL,
                    abstained INTEGER NOT NULL,
                    confidence REAL NOT NULL,
                    retrieval_ms REAL NOT NULL,
                    llm_ms REAL NOT NULL,
                    total_ms REAL NOT NULL,
                    created_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS users (
                    id TEXT PRIMARY KEY,
                    username TEXT NOT NULL UNIQUE,
                    full_name TEXT NOT NULL DEFAULT '',
                    password_hash TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'basic',
                    created_at TEXT NOT NULL
                );

                CREATE INDEX IF NOT EXISTS idx_documents_category ON documents(category_id);
                CREATE INDEX IF NOT EXISTS idx_chat_messages_session ON chat_messages(session_id);
                CREATE INDEX IF NOT EXISTS idx_qa_corrections_cat ON qa_corrections(category_id);

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value_json TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                """
            )

    # ---------- Users ----------
    def create_user(self, data: Dict[str, Any]) -> Dict[str, Any]:
        uid = data.get("id") or f"usr_{uuid.uuid4().hex[:8]}"
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO users (id, username, full_name, password_hash, role, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    uid,
                    data["username"].strip().lower(),
                    data.get("full_name", ""),
                    data["password_hash"],
                    data.get("role", "basic"),
                    now,
                ),
            )
        return self.get_user_by_id(uid)  # type: ignore

    def get_user_by_id(self, user_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE id = ?", (user_id,)).fetchone()
            return self._row_to_dict(row)

    def get_user_by_username(self, username: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM users WHERE LOWER(username) = LOWER(?)", (username.strip(),)).fetchone()
            return self._row_to_dict(row)

    def list_users(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT id, username, full_name, role, created_at FROM users ORDER BY created_at ASC").fetchall()
            return [dict(r) for r in rows]

    # ---------- Helper deserializers ----------
    @staticmethod
    def _row_to_dict(row: Optional[sqlite3.Row]) -> Optional[Dict[str, Any]]:
        if row is None:
            return None
        d = dict(row)
        d.pop("total_docs", None)
        d.pop("pending_docs", None)
        return d

    def get_setting(self, key: str, default: Any = None) -> Any:
        with self.connection() as conn:
            row = conn.execute("SELECT value_json FROM app_settings WHERE key = ?", (key,)).fetchone()
            if not row:
                return default
            return json.loads(row["value_json"])

    def set_setting(self, key: str, value: Any) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (key, value_json, updated_at)
                VALUES (?, ?, ?)
                ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                """,
                (key, json.dumps(value), utc_now_iso()),
            )

    def get_all_settings(self) -> Dict[str, Any]:
        with self.connection() as conn:
            rows = conn.execute("SELECT key, value_json FROM app_settings").fetchall()
            return {r["key"]: json.loads(r["value_json"]) for r in rows}

    # ---------- Personas ----------
    def list_personas(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM personas ORDER BY is_default DESC, name ASC").fetchall()
            return [dict(r) for r in rows]

    def get_persona(self, persona_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM personas WHERE id = ?", (persona_id,)).fetchone()
            return self._row_to_dict(row)

    def upsert_persona(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        pid = data.get("id") or f"persona_{uuid.uuid4().hex[:8]}"
        is_default = 1 if data.get("is_default") else 0
        with self.connection() as conn:
            if is_default:
                conn.execute("UPDATE personas SET is_default = 0")
            existing = conn.execute("SELECT id, created_at FROM personas WHERE id = ?", (pid,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE personas SET name=?, role_title=?, tone=?, system_instructions=?,
                    response_style=?, is_default=?, updated_at=? WHERE id=?
                    """,
                    (
                        data["name"],
                        data["role_title"],
                        data["tone"],
                        data["system_instructions"],
                        data.get("response_style", "structured"),
                        is_default,
                        now,
                        pid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO personas (id, name, role_title, tone, system_instructions, response_style, is_default, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        pid,
                        data["name"],
                        data["role_title"],
                        data["tone"],
                        data["system_instructions"],
                        data.get("response_style", "structured"),
                        is_default,
                        now,
                        now,
                    ),
                )
        return self.get_persona(pid)  # type: ignore

    def delete_persona(self, persona_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM personas WHERE id = ?", (persona_id,))
            return cur.rowcount > 0

    # ---------- Compliance Profiles ----------
    def _decode_compliance(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["rules"] = json.loads(d.pop("rules_json", "[]"))
        d["redaction_rules"] = json.loads(d.pop("redaction_rules_json", "[]"))
        d["require_citations"] = bool(d["require_citations"])
        d["block_speculation"] = bool(d["block_speculation"])
        return d

    def list_compliance_profiles(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute("SELECT * FROM compliance_profiles ORDER BY name ASC").fetchall()
            return [self._decode_compliance(r) for r in rows]

    def get_compliance_profile(self, profile_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM compliance_profiles WHERE id = ?", (profile_id,)).fetchone()
            return self._decode_compliance(row) if row else None

    def upsert_compliance_profile(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        cid = data.get("id") or f"comp_{uuid.uuid4().hex[:8]}"
        rules_json = json.dumps(data.get("rules", []))
        redaction_json = json.dumps(data.get("redaction_rules", []))
        with self.connection() as conn:
            existing = conn.execute("SELECT id FROM compliance_profiles WHERE id = ?", (cid,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE compliance_profiles SET name=?, description=?, strictness=?,
                    require_citations=?, block_speculation=?, mandatory_disclaimer=?,
                    rules_json=?, redaction_rules_json=?, updated_at=? WHERE id=?
                    """,
                    (
                        data["name"],
                        data.get("description", ""),
                        data.get("strictness", "strict"),
                        1 if data.get("require_citations", True) else 0,
                        1 if data.get("block_speculation", True) else 0,
                        data.get("mandatory_disclaimer", ""),
                        rules_json,
                        redaction_json,
                        now,
                        cid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO compliance_profiles (id, name, description, strictness, require_citations, block_speculation, mandatory_disclaimer, rules_json, redaction_rules_json, created_at, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        cid,
                        data["name"],
                        data.get("description", ""),
                        data.get("strictness", "strict"),
                        1 if data.get("require_citations", True) else 0,
                        1 if data.get("block_speculation", True) else 0,
                        data.get("mandatory_disclaimer", ""),
                        rules_json,
                        redaction_json,
                        now,
                        now,
                    ),
                )
        return self.get_compliance_profile(cid)  # type: ignore

    def delete_compliance_profile(self, profile_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM compliance_profiles WHERE id = ?", (profile_id,))
            return cur.rowcount > 0

    # ---------- Categories ----------
    def _decode_category(self, row: sqlite3.Row, doc_count: int = 0, pending_count: int = 0) -> Dict[str, Any]:
        d = dict(row)
        d.pop("total_docs", None)
        d.pop("pending_docs", None)
        d["visible_business"] = bool(d["visible_business"])
        d["visible_basic"] = bool(d["visible_basic"])
        d["auto_update_index"] = bool(d["auto_update_index"])
        d["redaction_rules"] = json.loads(d.pop("redaction_rules_json", "[]"))
        d["doc_count"] = doc_count
        d["pending_doc_count"] = pending_count
        return d

    def list_categories(self) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT c.*,
                       COUNT(d.id) AS total_docs,
                       COALESCE(SUM(CASE WHEN d.index_status != 'indexed' THEN 1 ELSE 0 END), 0) AS pending_docs
                FROM categories c
                LEFT JOIN documents d ON d.category_id = c.id
                GROUP BY c.id
                ORDER BY c.created_at ASC
                """
            ).fetchall()
            return [
                self._decode_category(
                    r,
                    doc_count=r["total_docs"] or 0,
                    pending_count=r["pending_docs"] or 0,
                )
                for r in rows
            ]

    def get_category(self, category_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM categories WHERE id = ?", (category_id,)).fetchone()
            if not row:
                return None
            counts = conn.execute(
                """
                SELECT COUNT(*) AS total,
                       SUM(CASE WHEN index_status != 'indexed' THEN 1 ELSE 0 END) AS pending
                FROM documents WHERE category_id = ?
                """,
                (category_id,),
            ).fetchone()
            return self._decode_category(
                row,
                doc_count=counts["total"] or 0,
                pending_count=counts["pending"] or 0,
            )

    def get_category_by_name_or_slug(self, identifier: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute(
                "SELECT * FROM categories WHERE id = ? OR slug = ? OR LOWER(name) = LOWER(?)",
                (identifier, identifier, identifier),
            ).fetchone()
            if not row:
                return None
            return self.get_category(row["id"])

    def create_category(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        cid = data.get("id") or f"cat_{uuid.uuid4().hex[:8]}"
        name = data["name"].strip()
        slug = data.get("slug") or "".join(c.lower() if c.isalnum() else "_" for c in name).strip("_")
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO categories (
                    id, name, slug, description, visibility, visible_business, visible_basic,
                    auto_update_index, index_status, default_persona_id, compliance_profile_id,
                    redaction_rules_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    cid,
                    name,
                    slug,
                    data.get("description", ""),
                    data.get("visibility", "public"),
                    1 if data.get("visible_business", True) else 0,
                    1 if data.get("visible_basic", True) else 0,
                    1 if data.get("auto_update_index", True) else 0,
                    data.get("index_status", "not_built"),
                    data.get("default_persona_id"),
                    data.get("compliance_profile_id"),
                    json.dumps(data.get("redaction_rules", [])),
                    now,
                    now,
                ),
            )
        return self.get_category(cid)  # type: ignore

    def update_category(self, category_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        allowed = {
            "name",
            "description",
            "visibility",
            "visible_business",
            "visible_basic",
            "auto_update_index",
            "index_status",
            "index_built_at",
            "chunk_count",
            "default_persona_id",
            "compliance_profile_id",
            "redaction_rules",
        }
        fields = []
        values = []
        for k, v in updates.items():
            if k not in allowed:
                continue
            if k in ("visible_business", "visible_basic", "auto_update_index"):
                fields.append(f"{k} = ?")
                values.append(1 if v else 0)
            elif k == "redaction_rules":
                fields.append("redaction_rules_json = ?")
                values.append(json.dumps(v))
            else:
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return self.get_category(category_id)
        fields.append("updated_at = ?")
        values.append(utc_now_iso())
        values.append(category_id)
        with self.connection() as conn:
            conn.execute(f"UPDATE categories SET {', '.join(fields)} WHERE id = ?", values)
        return self.get_category(category_id)

    def delete_category(self, category_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM categories WHERE id = ?", (category_id,))
            return cur.rowcount > 0

    # ---------- Documents ----------
    def _decode_doc(self, row: sqlite3.Row) -> Dict[str, Any]:
        d = dict(row)
        d["content_markings"] = json.loads(d.pop("content_markings_json", '["General"]'))
        d["doc_metadata"] = json.loads(d.pop("doc_metadata_json", "{}"))
        return d

    def list_documents(self, category_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            if category_id:
                rows = conn.execute(
                    "SELECT * FROM documents WHERE category_id = ? ORDER BY uploaded_at DESC",
                    (category_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM documents ORDER BY uploaded_at DESC").fetchall()
            return [self._decode_doc(r) for r in rows]

    def get_document(self, doc_id: str) -> Optional[Dict[str, Any]]:
        with self.connection() as conn:
            row = conn.execute("SELECT * FROM documents WHERE id = ?", (doc_id,)).fetchone()
            return self._decode_doc(row) if row else None

    def add_document(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        did = data.get("id") or f"doc_{uuid.uuid4().hex[:10]}"
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO documents (
                    id, category_id, filename, original_filename, file_path, file_ext,
                    file_size, sha256, content_markings_json, page_count, chunk_count,
                    index_status, doc_metadata_json, extracted_preview, uploaded_at, indexed_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    did,
                    data["category_id"],
                    data["filename"],
                    data["original_filename"],
                    data["file_path"],
                    data["file_ext"],
                    data["file_size"],
                    data["sha256"],
                    json.dumps(data.get("content_markings", ["General"])),
                    data.get("page_count", 1),
                    data.get("chunk_count", 0),
                    data.get("index_status", "pending"),
                    json.dumps(data.get("doc_metadata", {})),
                    data.get("extracted_preview", ""),
                    now,
                    data.get("indexed_at"),
                ),
            )
        return self.get_document(did)  # type: ignore

    def update_document(self, doc_id: str, updates: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        fields = []
        values = []
        for k, v in updates.items():
            if k == "content_markings":
                fields.append("content_markings_json = ?")
                values.append(json.dumps(v))
            elif k == "doc_metadata":
                fields.append("doc_metadata_json = ?")
                values.append(json.dumps(v))
            elif k in ("chunk_count", "index_status", "indexed_at", "page_count", "extracted_preview"):
                fields.append(f"{k} = ?")
                values.append(v)
        if not fields:
            return self.get_document(doc_id)
        values.append(doc_id)
        with self.connection() as conn:
            conn.execute(f"UPDATE documents SET {', '.join(fields)} WHERE id = ?", values)
        return self.get_document(doc_id)

    def delete_document(self, doc_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM documents WHERE id = ?", (doc_id,))
            return cur.rowcount > 0

    # ---------- QA Corrections & Runs ----------
    def list_qa_corrections(self, category_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            if category_id:
                rows = conn.execute(
                    "SELECT * FROM qa_corrections WHERE category_id = ? ORDER BY updated_at DESC",
                    (category_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM qa_corrections ORDER BY updated_at DESC").fetchall()
            res = []
            for r in rows:
                d = dict(r)
                d["applied_to_index"] = bool(d["applied_to_index"])
                res.append(d)
            return res

    def upsert_qa_correction(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        qid = data.get("id") or f"qa_{uuid.uuid4().hex[:8]}"
        with self.connection() as conn:
            existing = conn.execute("SELECT id FROM qa_corrections WHERE id = ?", (qid,)).fetchone()
            if existing:
                conn.execute(
                    """
                    UPDATE qa_corrections SET category_id=?, primary_document_id=?, question=?,
                    expected_answer=?, rag_answer_before=?, status=?, section_ref=?, notes=?,
                    applied_to_index=?, chunk_id=?, updated_at=? WHERE id=?
                    """,
                    (
                        data["category_id"],
                        data.get("primary_document_id"),
                        data["question"],
                        data["expected_answer"],
                        data.get("rag_answer_before", ""),
                        data.get("status", "corrected"),
                        data.get("section_ref", ""),
                        data.get("notes", ""),
                        1 if data.get("applied_to_index") else 0,
                        data.get("chunk_id"),
                        now,
                        qid,
                    ),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO qa_corrections (
                        id, category_id, primary_document_id, question, expected_answer,
                        rag_answer_before, status, section_ref, notes, applied_to_index, chunk_id,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        qid,
                        data["category_id"],
                        data.get("primary_document_id"),
                        data["question"],
                        data["expected_answer"],
                        data.get("rag_answer_before", ""),
                        data.get("status", "corrected"),
                        data.get("section_ref", ""),
                        data.get("notes", ""),
                        1 if data.get("applied_to_index") else 0,
                        data.get("chunk_id"),
                        now,
                        now,
                    ),
                )
            row = conn.execute("SELECT * FROM qa_corrections WHERE id = ?", (qid,)).fetchone()
            d = dict(row)
            d["applied_to_index"] = bool(d["applied_to_index"])
            return d

    def delete_qa_correction(self, qa_id: str) -> bool:
        with self.connection() as conn:
            cur = conn.execute("DELETE FROM qa_corrections WHERE id = ?", (qa_id,))
            return cur.rowcount > 0

    def add_qa_run(self, data: Dict[str, Any]) -> Dict[str, Any]:
        now = utc_now_iso()
        rid = data.get("id") or f"run_{uuid.uuid4().hex[:8]}"
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO qa_runs (
                    id, category_id, primary_document_id, provider, model, total_count,
                    passed_count, failed_count, corrected_count, accuracy_before, accuracy_after,
                    results_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    rid,
                    data["category_id"],
                    data.get("primary_document_id"),
                    data["provider"],
                    data["model"],
                    data["total_count"],
                    data["passed_count"],
                    data["failed_count"],
                    data.get("corrected_count", 0),
                    data["accuracy_before"],
                    data["accuracy_after"],
                    json.dumps(data.get("results", [])),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM qa_runs WHERE id = ?", (rid,)).fetchone()
            d = dict(row)
            d["results"] = json.loads(d.pop("results_json", "[]"))
            return d

    def list_qa_runs(self, category_id: Optional[str] = None) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            if category_id:
                rows = conn.execute(
                    "SELECT * FROM qa_runs WHERE category_id = ? ORDER BY created_at DESC LIMIT 20",
                    (category_id,),
                ).fetchall()
            else:
                rows = conn.execute("SELECT * FROM qa_runs ORDER BY created_at DESC LIMIT 20").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["results"] = json.loads(d.pop("results_json", "[]"))
                out.append(d)
            return out

    # ---------- Chat Sessions & Logs ----------
    def ensure_chat_session(self, session_id: str, category_scope: str = "all_public", title: str = "FinBase Support") -> None:
        now = utc_now_iso()
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO chat_sessions (id, title, category_scope, created_at, updated_at)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET updated_at = excluded.updated_at
                """,
                (session_id, title, category_scope, now, now),
            )

    def add_chat_message(
        self,
        session_id: str,
        role: str,
        content: str,
        rewritten_query: Optional[str] = None,
        grounded: bool = True,
        confidence: float = 0.0,
        sources: Optional[List[Dict[str, Any]]] = None,
        reasoning_trace: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        now = utc_now_iso()
        mid = f"msg_{uuid.uuid4().hex[:10]}"
        self.ensure_chat_session(session_id)
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO chat_messages (
                    id, session_id, role, content, rewritten_query, grounded,
                    confidence, sources_json, reasoning_trace_json, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    mid,
                    session_id,
                    role,
                    content,
                    rewritten_query,
                    1 if grounded else 0,
                    confidence,
                    json.dumps(sources or []),
                    json.dumps(reasoning_trace or {}),
                    now,
                ),
            )
            row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (mid,)).fetchone()
            d = dict(row)
            d["grounded"] = bool(d["grounded"])
            d["sources"] = json.loads(d.pop("sources_json", "[]"))
            d["reasoning_trace"] = json.loads(d.pop("reasoning_trace_json", "{}"))
            return d

    def get_chat_history(self, session_id: str, limit: int = 12) -> List[Dict[str, Any]]:
        with self.connection() as conn:
            rows = conn.execute(
                """
                SELECT * FROM (
                    SELECT * FROM chat_messages WHERE session_id = ? ORDER BY created_at DESC LIMIT ?
                ) ORDER BY created_at ASC
                """,
                (session_id, limit),
            ).fetchall()
            out = []
            for r in rows:
                d = dict(r)
                d["grounded"] = bool(d["grounded"])
                d["sources"] = json.loads(d.pop("sources_json", "[]"))
                d["reasoning_trace"] = json.loads(d.pop("reasoning_trace_json", "{}"))
                out.append(d)
            return out

    def clear_chat_session(self, session_id: str) -> None:
        with self.connection() as conn:
            conn.execute("DELETE FROM chat_sessions WHERE id = ?", (session_id,))

    def log_query(
        self,
        session_id: Optional[str],
        category_scope: str,
        question: str,
        provider: Optional[str],
        model: Optional[str],
        grounded: bool,
        abstained: bool,
        confidence: float,
        retrieval_ms: float,
        llm_ms: float,
        total_ms: float,
    ) -> None:
        with self.connection() as conn:
            conn.execute(
                """
                INSERT INTO query_logs (
                    id, session_id, category_scope, question, provider, model,
                    grounded, abstained, confidence, retrieval_ms, llm_ms, total_ms, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    f"log_{uuid.uuid4().hex[:10]}",
                    session_id,
                    category_scope,
                    question,
                    provider,
                    model,
                    1 if grounded else 0,
                    1 if abstained else 0,
                    confidence,
                    retrieval_ms,
                    llm_ms,
                    total_ms,
                    utc_now_iso(),
                ),
            )

    def get_observability_stats(self) -> Dict[str, Any]:
        with self.connection() as conn:
            row = conn.execute(
                """
                SELECT COUNT(*) AS total_queries,
                       SUM(CASE WHEN grounded = 1 THEN 1 ELSE 0 END) AS grounded_count,
                       SUM(CASE WHEN abstained = 1 THEN 1 ELSE 0 END) AS abstained_count,
                       AVG(confidence) AS avg_confidence,
                       AVG(retrieval_ms) AS avg_retrieval_ms,
                       AVG(llm_ms) AS avg_llm_ms,
                       AVG(total_ms) AS avg_total_ms
                FROM query_logs
                """
            ).fetchone()
            recent = conn.execute(
                "SELECT * FROM query_logs ORDER BY created_at DESC LIMIT 20"
            ).fetchall()
            return {
                "total_queries": row["total_queries"] or 0,
                "grounded_count": row["grounded_count"] or 0,
                "abstained_count": row["abstained_count"] or 0,
                "avg_confidence": round(float(row["avg_confidence"] or 0.0), 3),
                "avg_retrieval_ms": round(float(row["avg_retrieval_ms"] or 0.0), 1),
                "avg_llm_ms": round(float(row["avg_llm_ms"] or 0.0), 1),
                "avg_total_ms": round(float(row["avg_total_ms"] or 0.0), 1),
                "recent_logs": [dict(r) for r in recent],
            }


db = Database()
