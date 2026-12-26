from typing import Any, Dict, List, Optional

from app.config import settings
from app.database import db
from app.services.vector_store import tokenize_for_bm25, vector_store_manager


class HybridRetriever:
    """
    Hybrid Dense (Chroma cosine) + Sparse (BM25) retriever with:
    - Access-controlled multi-category or single-category scope
    - Reciprocal Rank Fusion (RRF) + weighted scoring
    - Near-duplicate suppression across repetitive policy/FAQ clones
    - Content-marking authority boost (Supervised / Verified QA Corrections)
    - Calibrated relevance threshold gate to prevent hallucination on out-of-scope queries
    """

    def resolve_target_categories(self, category_scope: str, user_role: str = "admin") -> List[Dict[str, Any]]:
        all_cats = db.list_categories()
        if category_scope and category_scope not in ("all", "all_public", "public"):
            cat = db.get_category(category_scope) or db.get_category_by_name_or_slug(category_scope)
            if not cat:
                return []
            if not self._role_can_access(cat, user_role):
                return []
            return [cat]

        eligible = []
        for cat in all_cats:
            if category_scope in ("all_public", "public") and cat["visibility"] != "public":
                continue
            if self._role_can_access(cat, user_role):
                eligible.append(cat)
        return eligible

    @staticmethod
    def _role_can_access(cat: Dict[str, Any], user_role: str) -> bool:
        role = (user_role or "admin").lower()
        if role == "admin":
            return True
        if cat["visibility"] == "private":
            if role == "business" and cat["visible_business"]:
                return True
            if role == "basic" and cat["visible_basic"]:
                return True
            return False
        # public category still checks role toggles if disabled explicitly
        if role == "business":
            return cat["visible_business"]
        if role == "basic":
            return cat["visible_basic"]
        return True

    def _bm25_search_category(self, category_id: str, query: str, k: int = 12) -> List[Dict[str, Any]]:
        records, bm25 = vector_store_manager.get_bm25_index(category_id)
        if not records or bm25 is None:
            return []
        q_tokens = tokenize_for_bm25(query)
        if not q_tokens:
            return []
        scores = bm25.get_scores(q_tokens)
        max_s = max(scores) if len(scores) > 0 else 0.0
        if max_s <= 0:
            return []
        ranked = sorted(enumerate(scores), key=lambda x: x[1], reverse=True)[:k]
        out: List[Dict[str, Any]] = []
        for idx, raw_score in ranked:
            if raw_score <= 0:
                continue
            rec = records[idx]
            norm_score = float(raw_score) / (float(raw_score) + 4.0)
            out.append(
                {
                    "chunk_id": rec["id"],
                    "text": rec["text"],
                    "metadata": rec["metadata"],
                    "bm25_raw": float(raw_score),
                    "bm25_score": norm_score,
                }
            )
        return out

    def retrieve(
        self,
        query: str,
        category_scope: str = "all_public",
        user_role: str = "admin",
        top_k: Optional[int] = None,
        dense_weight: Optional[float] = None,
        bm25_weight: Optional[float] = None,
        relevance_threshold: Optional[float] = None,
        use_hybrid: bool = True,
        deduplicate: bool = True,
    ) -> Dict[str, Any]:
        top_k = top_k or int(db.get_setting("retrieval_top_k", settings.RETRIEVAL_TOP_K))
        dense_w = dense_weight if dense_weight is not None else float(db.get_setting("dense_weight", settings.DENSE_WEIGHT))
        bm25_w = bm25_weight if bm25_weight is not None else float(db.get_setting("bm25_weight", settings.BM25_WEIGHT))
        rel_thresh = (
            relevance_threshold
            if relevance_threshold is not None
            else float(db.get_setting("relevance_threshold", settings.RELEVANCE_THRESHOLD))
        )

        target_cats = self.resolve_target_categories(category_scope, user_role=user_role)
        active_cats = [c for c in target_cats if c["index_status"] in ("active", "stale") and c["chunk_count"] > 0]

        if not target_cats:
            return {
                "chunks": [],
                "sufficient_context": False,
                "max_dense_score": 0.0,
                "max_hybrid_score": 0.0,
                "reason": "Target category not found or access restricted for this user role.",
                "searched_categories": [],
            }
        if not active_cats:
            return {
                "chunks": [],
                "sufficient_context": False,
                "max_dense_score": 0.0,
                "max_hybrid_score": 0.0,
                "reason": "No built index available in the selected category. Build or update the index first.",
                "searched_categories": [c["name"] for c in target_cats],
            }

        candidates: Dict[str, Dict[str, Any]] = {}
        fetch_k = max(top_k * 4, 16)

        for cat in active_cats:
            cid = cat["id"]
            dense_hits = vector_store_manager.query_dense(cid, query, k=fetch_k)
            for rank, item in enumerate(dense_hits, 1):
                chid = item["chunk_id"] or f"{cid}_d_{rank}"
                entry = candidates.setdefault(
                    chid,
                    {
                        "chunk_id": chid,
                        "text": item["text"],
                        "metadata": item["metadata"],
                        "dense_score": 0.0,
                        "bm25_score": 0.0,
                        "rrf_score": 0.0,
                    },
                )
                entry["dense_score"] = max(entry["dense_score"], item["dense_score"])
                entry["rrf_score"] += 1.0 / (50 + rank)

            if use_hybrid:
                bm25_hits = self._bm25_search_category(cid, query, k=fetch_k)
                for rank, item in enumerate(bm25_hits, 1):
                    chid = item["chunk_id"] or f"{cid}_b_{rank}"
                    entry = candidates.setdefault(
                        chid,
                        {
                            "chunk_id": chid,
                            "text": item["text"],
                            "metadata": item["metadata"],
                            "dense_score": 0.0,
                            "bm25_score": 0.0,
                            "rrf_score": 0.0,
                        },
                    )
                    entry["bm25_score"] = max(entry["bm25_score"], item["bm25_score"])
                    entry["rrf_score"] += 1.0 / (50 + rank)

        if not candidates:
            return {
                "chunks": [],
                "sufficient_context": False,
                "max_dense_score": 0.0,
                "max_hybrid_score": 0.0,
                "reason": "No matching chunks found in the indexed knowledge base.",
                "searched_categories": [c["name"] for c in active_cats],
            }

        scored: List[Dict[str, Any]] = []
        for entry in candidates.values():
            meta = entry["metadata"]
            base_score = (dense_w * entry["dense_score"]) + (bm25_w * entry["bm25_score"] if use_hybrid else 0.0)
            # Subtle authority boost for human-verified QA corrections & supervised docs
            authority_boost = 0.0
            if meta.get("source_type") == "qa_correction":
                authority_boost = 0.14
            elif meta.get("is_supervised"):
                authority_boost = 0.03
            # Subtle preference for core policy sections / tables over repetitive FAQ blocks when scores tie
            sec_title = str(meta.get("section", ""))
            if "[TABLE]" in entry["text"]:
                authority_boost += 0.03
            if not sec_title.startswith("Q"):
                authority_boost += 0.02

            final_score = base_score + (0.25 * entry["rrf_score"] * 10) + authority_boost
            entry["hybrid_score"] = round(min(1.0, base_score + authority_boost), 4)
            entry["rank_score"] = round(final_score, 4)
            scored.append(entry)

        scored.sort(key=lambda x: x["rank_score"], reverse=True)

        # Deduplicate repeated FAQ/clause clones by content_signature
        selected: List[Dict[str, Any]] = []
        seen_sigs = set()
        for item in scored:
            sig = item["metadata"].get("content_signature") or item["chunk_id"]
            if deduplicate and sig in seen_sigs:
                continue
            seen_sigs.add(sig)
            selected.append(item)
            if len(selected) >= top_k:
                break

        max_dense = max((c["dense_score"] for c in scored), default=0.0)
        max_bm25 = max((c["bm25_score"] for c in scored), default=0.0)
        max_hybrid = max((c["hybrid_score"] for c in scored), default=0.0)

        # Grounding gate: require strong semantic match (or moderately strong + exact lexical hit)
        sufficient = (max_dense >= rel_thresh) or (max_dense >= (rel_thresh * 0.88) and max_bm25 >= 0.72)
        reason = "Relevant grounded context retrieved." if sufficient else (
            f"Best retrieval relevance ({max_dense:.3f}) is below calibrated threshold ({rel_thresh:.2f})."
        )

        return {
            "chunks": selected,
            "sufficient_context": sufficient,
            "max_dense_score": round(max_dense, 4),
            "max_hybrid_score": round(max_hybrid, 4),
            "reason": reason,
            "searched_categories": [c["name"] for c in active_cats],
        }


hybrid_retriever = HybridRetriever()
