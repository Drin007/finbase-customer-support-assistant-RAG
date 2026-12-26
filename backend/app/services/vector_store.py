import json
import re
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional

import chromadb
from langchain_chroma import Chroma
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from app.config import settings
from app.database import db, utc_now_iso
from app.services.chunking import chunk_document_pages
from app.services.document_loader import load_document
from app.services.embeddings import get_embeddings
from app.services.preprocessing import preprocess_pages


def tokenize_for_bm25(text: str) -> List[str]:
    return re.findall(r"[a-z0-9₹%\.\-\+]+", text.lower())


class VectorStoreManager:
    """
    Manages per-category ChromaDB vector collections and parallel BM25 lexical stores.
    Supports Build Index, Incremental Update Index, Delete Index, and Verified QA Correction upserts.
    """

    def __init__(self, persist_dir: Optional[str] = None):
        self.persist_dir = Path(persist_dir or settings.VECTOR_DB_PATH)
        self.persist_dir.mkdir(parents=True, exist_ok=True)
        self.bm25_dir = self.persist_dir / "bm25"
        self.bm25_dir.mkdir(parents=True, exist_ok=True)
        self._client = chromadb.PersistentClient(path=str(self.persist_dir))
        self._lock = threading.RLock()
        self._bm25_records_cache: Dict[str, List[Dict[str, Any]]] = {}
        self._bm25_model_cache: Dict[str, BM25Okapi] = {}

    @staticmethod
    def collection_name(category_id: str) -> str:
        clean = re.sub(r"[^a-zA-Z0-9_-]", "_", category_id)
        name = f"cat_{clean}"
        return name[:63]

    def _get_chroma(self, category_id: str) -> Chroma:
        return Chroma(
            client=self._client,
            collection_name=self.collection_name(category_id),
            embedding_function=get_embeddings(),
            collection_metadata={"hnsw:space": "cosine"},
        )

    def _bm25_path(self, category_id: str) -> Path:
        return self.bm25_dir / f"{category_id}.json"

    def _save_bm25_records(self, category_id: str, records: List[Dict[str, Any]]) -> None:
        self._bm25_path(category_id).write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )
        self._bm25_records_cache.pop(category_id, None)
        self._bm25_model_cache.pop(category_id, None)

    def load_bm25_records(self, category_id: str) -> List[Dict[str, Any]]:
        if category_id in self._bm25_records_cache:
            return self._bm25_records_cache[category_id]
        p = self._bm25_path(category_id)
        if not p.exists():
            return []
        try:
            recs = json.loads(p.read_text(encoding="utf-8"))
            self._bm25_records_cache[category_id] = recs
            return recs
        except Exception:
            return []

    def get_bm25_index(self, category_id: str):
        records = self.load_bm25_records(category_id)
        if not records:
            return [], None
        model = self._bm25_model_cache.get(category_id)
        if model is None:
            corpus_tokens = [r["tokens"] for r in records]
            model = BM25Okapi(corpus_tokens)
            self._bm25_model_cache[category_id] = model
        return records, model

    def _sync_bm25_from_chroma(self, category_id: str) -> int:
        col_name = self.collection_name(category_id)
        try:
            col = self._client.get_collection(col_name)
        except Exception:
            self._save_bm25_records(category_id, [])
            return 0
        payload = col.get(include=["documents", "metadatas"])
        ids = payload.get("ids") or []
        docs = payload.get("documents") or []
        metas = payload.get("metadatas") or []
        records = []
        for cid, txt, meta in zip(ids, docs, metas):
            records.append(
                {
                    "id": cid,
                    "text": txt,
                    "tokens": tokenize_for_bm25(txt),
                    "metadata": meta or {},
                }
            )
        self._save_bm25_records(category_id, records)
        return len(records)

    def _build_qa_correction_document(self, qa: Dict[str, Any], category_name: str, primary_filename: str = "") -> Document:
        qa_id = qa["id"]
        chunk_id = qa.get("chunk_id") or f"qa_corr_{qa_id}"
        sec_ref = qa.get("section_ref") or "Verified Human QA Correction"
        doc_label = primary_filename or "Primary Document"
        content = (
            f"[VERIFIED HUMAN-AUTHORIZED QA CORRECTION | Document: {doc_label} | Section: {sec_ref} | Marking: Supervised (Human Authorized)]\n"
            f"Question: {qa['question']}\n"
            f"Authoritative Verified Answer: {qa['expected_answer']}\n"
            f"{('Reviewer Notes: ' + qa['notes']) if qa.get('notes') else ''}"
        ).strip()
        return Document(
            page_content=content,
            metadata={
                "chunk_id": chunk_id,
                "document_id": qa.get("primary_document_id") or qa_id,
                "filename": f"{doc_label} (Verified QA)",
                "category_id": qa["category_id"],
                "category_name": category_name,
                "page": 1,
                "section": sec_ref[:240],
                "clause_codes": "VERIFIED-QA",
                "content_markings": "Supervised (Human Authorized)",
                "is_supervised": True,
                "is_ai_generated": False,
                "is_general": False,
                "effective_date": "",
                "document_code": "QA-VERIFIED",
                "source_type": "qa_correction",
                "content_signature": f"qa_{qa_id}",
                "raw_snippet": f"Q: {qa['question']}\nA: {qa['expected_answer']}"[:600],
            },
        )

    def _chunk_single_document(self, doc_record: Dict[str, Any], category_name: str) -> List[Document]:
        chunk_size = int(db.get_setting("chunk_size", settings.CHUNK_SIZE))
        chunk_overlap = int(db.get_setting("chunk_overlap", settings.CHUNK_OVERLAP))
        existing_meta = doc_record.get("doc_metadata") or {}
        raw_override = existing_meta.get("raw_text_override")
        ai_exceptions = existing_meta.get("ai_exceptions") or []

        if isinstance(raw_override, str) and raw_override.strip():
            cleaned_pages = [{"page": 1, "text": raw_override, "tables": []}]
            doc_meta = {**existing_meta}
        else:
            pages, doc_meta = load_document(doc_record["file_path"])
            cleaned_pages = preprocess_pages(pages)
            if existing_meta.get("ai_exceptions"):
                doc_meta["ai_exceptions"] = existing_meta["ai_exceptions"]

        preview = "\n\n".join(p["text"] for p in cleaned_pages[:2])[:1500]
        db.update_document(
            doc_record["id"],
            {
                "page_count": doc_meta.get("page_count", len(cleaned_pages)),
                "doc_metadata": doc_meta,
                "extracted_preview": preview,
            },
        )
        refreshed = db.get_document(doc_record["id"]) or doc_record
        chunks = chunk_document_pages(
            cleaned_pages,
            refreshed,
            category_name=category_name,
            chunk_size=chunk_size,
            chunk_overlap=chunk_overlap,
        )
        if ai_exceptions:
            exc_text = (
                f"[AI DOCUMENT EXCEPTIONS | Document: {doc_record['original_filename']} | "
                f"Marking: {', '.join(doc_record.get('content_markings', ['General']))}]\n"
                + "\n".join(f"- {ex}" for ex in ai_exceptions)
            )
            chunks.insert(
                0,
                Document(
                    page_content=exc_text,
                    metadata={
                        "chunk_id": f"{doc_record['id']}_exceptions",
                        "document_id": doc_record["id"],
                        "filename": doc_record["original_filename"],
                        "category_id": doc_record["category_id"],
                        "category_name": category_name,
                        "page": 1,
                        "section": "AI Document Exceptions & Overrides",
                        "clause_codes": "DOC-EXCEPTION",
                        "content_markings": ", ".join(doc_record.get("content_markings", ["General"])),
                        "is_supervised": True,
                        "is_ai_generated": False,
                        "is_general": True,
                        "effective_date": doc_meta.get("effective_date", ""),
                        "document_code": doc_meta.get("document_code", ""),
                        "source_type": "document",
                        "content_signature": f"exc_{doc_record['id']}",
                        "raw_snippet": exc_text[:600],
                    },
                ),
            )
        return chunks

    def build_index(self, category_id: str) -> Dict[str, Any]:
        """Full clean index build for a category (re-creates Chroma collection + BM25 corpus)."""
        with self._lock:
            cat = db.get_category(category_id)
            if not cat:
                raise ValueError(f"Category '{category_id}' not found.")

            docs = db.list_documents(category_id)
            qa_items = db.list_qa_corrections(category_id)
            if not docs and not qa_items:
                raise ValueError("Cannot build index: category has no uploaded documents.")

            # Delete existing collection if present
            col_name = self.collection_name(category_id)
            try:
                self._client.delete_collection(col_name)
            except Exception:
                pass

            chroma = self._get_chroma(category_id)
            all_lc_docs: List[Document] = []
            doc_map = {d["id"]: d for d in docs}

            for doc_rec in docs:
                chunks = self._chunk_single_document(doc_rec, cat["name"])
                all_lc_docs.extend(chunks)
                db.update_document(
                    doc_rec["id"],
                    {
                        "chunk_count": len(chunks),
                        "index_status": "indexed",
                        "indexed_at": utc_now_iso(),
                    },
                )

            for qa in qa_items:
                if qa.get("status") in ("corrected", "verified") or qa.get("applied_to_index"):
                    primary_doc = doc_map.get(qa.get("primary_document_id") or "")
                    qa_doc = self._build_qa_correction_document(
                        qa, cat["name"], primary_doc["original_filename"] if primary_doc else ""
                    )
                    all_lc_docs.append(qa_doc)
                    db.upsert_qa_correction(
                        {
                            **qa,
                            "applied_to_index": True,
                            "chunk_id": qa_doc.metadata["chunk_id"],
                        }
                    )

            # Batch insert into ChromaDB
            batch_size = 200
            for i in range(0, len(all_lc_docs), batch_size):
                batch = all_lc_docs[i : i + batch_size]
                ids = [d.metadata["chunk_id"] for d in batch]
                chroma.add_documents(documents=batch, ids=ids)

            total_chunks = self._sync_bm25_from_chroma(category_id)
            db.update_category(
                category_id,
                {
                    "index_status": "active",
                    "index_built_at": utc_now_iso(),
                    "chunk_count": total_chunks,
                },
            )
            return {
                "category_id": category_id,
                "action": "build_index",
                "documents_indexed": len(docs),
                "qa_corrections_indexed": sum(1 for d in all_lc_docs if d.metadata.get("source_type") == "qa_correction"),
                "total_chunks": total_chunks,
                "index_status": "active",
            }

    def update_index(self, category_id: str) -> Dict[str, Any]:
        """Incremental update: indexes pending/modified documents and unapplied QA corrections."""
        with self._lock:
            cat = db.get_category(category_id)
            if not cat:
                raise ValueError(f"Category '{category_id}' not found.")

            if cat["index_status"] in ("not_built", "deleted"):
                return self.build_index(category_id)

            docs = db.list_documents(category_id)
            pending_docs = [d for d in docs if d["index_status"] != "indexed"]
            qa_items = db.list_qa_corrections(category_id)
            pending_qas = [
                q
                for q in qa_items
                if (q.get("status") in ("corrected", "verified")) and not q.get("applied_to_index")
            ]

            chroma = self._get_chroma(category_id)
            doc_map = {d["id"]: d for d in docs}
            added_chunks = 0

            for doc_rec in pending_docs:
                # Remove old chunks for this document_id if any exist
                try:
                    chroma._collection.delete(where={"document_id": doc_rec["id"]})
                except Exception:
                    pass
                chunks = self._chunk_single_document(doc_rec, cat["name"])
                for i in range(0, len(chunks), 200):
                    batch = chunks[i : i + 200]
                    chroma.add_documents(
                        documents=batch,
                        ids=[d.metadata["chunk_id"] for d in batch],
                    )
                added_chunks += len(chunks)
                db.update_document(
                    doc_rec["id"],
                    {
                        "chunk_count": len(chunks),
                        "index_status": "indexed",
                        "indexed_at": utc_now_iso(),
                    },
                )

            for qa in pending_qas:
                primary_doc = doc_map.get(qa.get("primary_document_id") or "")
                qa_doc = self._build_qa_correction_document(
                    qa, cat["name"], primary_doc["original_filename"] if primary_doc else ""
                )
                cid = qa_doc.metadata["chunk_id"]
                try:
                    chroma._collection.delete(ids=[cid])
                except Exception:
                    pass
                chroma.add_documents(documents=[qa_doc], ids=[cid])
                added_chunks += 1
                db.upsert_qa_correction(
                    {
                        **qa,
                        "applied_to_index": True,
                        "chunk_id": cid,
                    }
                )

            total_chunks = self._sync_bm25_from_chroma(category_id)
            db.update_category(
                category_id,
                {
                    "index_status": "active",
                    "index_built_at": utc_now_iso(),
                    "chunk_count": total_chunks,
                },
            )
            return {
                "category_id": category_id,
                "action": "update_index",
                "documents_updated": len(pending_docs),
                "qa_corrections_added": len(pending_qas),
                "chunks_added": added_chunks,
                "total_chunks": total_chunks,
                "index_status": "active",
            }

    def remove_document_from_index(self, category_id: str, document_id: str) -> int:
        with self._lock:
            col_name = self.collection_name(category_id)
            try:
                col = self._client.get_collection(col_name)
                col.delete(where={"document_id": document_id})
            except Exception:
                pass
            total = self._sync_bm25_from_chroma(category_id)
            db.update_category(category_id, {"chunk_count": total})
            return total

    def upsert_qa_correction_chunk(self, qa: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            cat = db.get_category(qa["category_id"])
            if not cat:
                raise ValueError("Category not found.")
            primary_doc = db.get_document(qa["primary_document_id"]) if qa.get("primary_document_id") else None
            qa_doc = self._build_qa_correction_document(
                qa, cat["name"], primary_doc["original_filename"] if primary_doc else ""
            )
            cid = qa_doc.metadata["chunk_id"]
            if cat["index_status"] in ("active", "stale"):
                chroma = self._get_chroma(cat["id"])
                try:
                    chroma._collection.delete(ids=[cid])
                except Exception:
                    pass
                chroma.add_documents(documents=[qa_doc], ids=[cid])
                total = self._sync_bm25_from_chroma(cat["id"])
                db.update_category(cat["id"], {"chunk_count": total, "index_status": "active"})
            updated = db.upsert_qa_correction({**qa, "applied_to_index": True, "chunk_id": cid, "status": "corrected"})
            return updated

    def delete_index(self, category_id: str) -> Dict[str, Any]:
        """Delete ChromaDB vector collection and BM25 index while retaining source files."""
        with self._lock:
            col_name = self.collection_name(category_id)
            try:
                self._client.delete_collection(col_name)
            except Exception:
                pass
            bm25_p = self._bm25_path(category_id)
            if bm25_p.exists():
                bm25_p.unlink()
            self._bm25_records_cache.pop(category_id, None)
            self._bm25_model_cache.pop(category_id, None)
            for doc_rec in db.list_documents(category_id):
                db.update_document(doc_rec["id"], {"chunk_count": 0, "index_status": "pending", "indexed_at": None})
            for qa in db.list_qa_corrections(category_id):
                db.upsert_qa_correction({**qa, "applied_to_index": False})
            db.update_category(
                category_id,
                {"index_status": "deleted", "index_built_at": None, "chunk_count": 0},
            )
            return {
                "category_id": category_id,
                "action": "delete_index",
                "index_status": "deleted",
                "total_chunks": 0,
            }

    def query_dense(self, category_id: str, query_text: str, k: int = 12) -> List[Dict[str, Any]]:
        col_name = self.collection_name(category_id)
        try:
            col = self._client.get_collection(col_name)
        except Exception:
            return []
        if col.count() == 0:
            return []
        chroma = self._get_chroma(category_id)
        results = chroma.similarity_search_with_score(query_text, k=min(k, col.count()))
        out: List[Dict[str, Any]] = []
        for doc, distance in results:
            # For cosine space in Chroma, distance is in [0, 2]; similarity = 1 - distance
            sim = max(0.0, min(1.0, 1.0 - float(distance)))
            out.append(
                {
                    "chunk_id": doc.metadata.get("chunk_id"),
                    "text": doc.page_content,
                    "metadata": doc.metadata,
                    "dense_score": sim,
                }
            )
        return out


vector_store_manager = VectorStoreManager()
