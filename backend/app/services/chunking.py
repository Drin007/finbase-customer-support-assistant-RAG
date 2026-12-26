import hashlib
import re
from typing import Any, Dict, List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter


HEADING_RE = re.compile(
    r"^(?:#{1,4}\s+.+|Section\s+[A-Za-z0-9\.\-]+:\s*.+|\d+\.\d+\s+[A-Z].+|Q\d{3}:\s*.+)$"
)
CLAUSE_CODE_RE = re.compile(
    r"\b(?:FB-[A-Z0-9\-]+|WLTH-[A-Z0-9\-]+|PAY-[A-Z0-9\-]+|CC-[A-Z0-9\-]+|SAV-[A-Z0-9\-]+|PL-[A-Z0-9\-]+|SEC-[A-Z0-9\-]+|MET-PL-\d+)\b"
)


def _compute_content_signature(text: str, section: str) -> str:
    """
    Compute a normalized content signature so structurally identical repeated templates
    (like Q001/Q011/Q041 or FB-WLTH-006..020) share a dedup group while preserving unique policies.
    """
    body = re.sub(r"^\[Document:[^\]]+\]\n?", "", text)
    norm = re.sub(r"\bQ\d{3}\b", "QXXX", body)
    norm = re.sub(r"\d+", "N", norm)
    norm = re.sub(r"\s+", " ", norm).strip().lower()
    return hashlib.sha1(norm[:550].encode("utf-8")).hexdigest()[:16]


def _segment_document_with_pages(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """
    Segment across page boundaries so multi-page sections and FAQs stay cohesive,
    tracking the starting page number for each segment.
    """
    segments: List[Dict[str, Any]] = []
    current_heading = "Overview"
    current_page = pages[0]["page"] if pages else 1
    current_lines: List[str] = []

    for page_obj in pages:
        page_num = page_obj["page"]
        page_text = (page_obj.get("text") or "").strip()
        if not page_text:
            continue
        for line in page_text.split("\n"):
            stripped = line.strip()
            if HEADING_RE.match(stripped):
                if current_lines:
                    body = "\n".join(current_lines).strip()
                    if body:
                        segments.append(
                            {
                                "section": current_heading,
                                "page": current_page,
                                "body": body,
                            }
                        )
                current_heading = stripped.lstrip("#").strip()
                current_page = page_num
                current_lines = [stripped]
            else:
                if not current_lines:
                    current_page = page_num
                current_lines.append(line)

    if current_lines:
        body = "\n".join(current_lines).strip()
        if body:
            segments.append(
                {
                    "section": current_heading,
                    "page": current_page,
                    "body": body,
                }
            )

    return segments


def chunk_document_pages(
    pages: List[Dict[str, Any]],
    doc_record: Dict[str, Any],
    category_name: str,
    chunk_size: int = 850,
    chunk_overlap: int = 120,
) -> List[Document]:
    """
    Create cross-page structure-aware LangChain Documents with rich metadata (source, page,
    section, content_markings, clause_codes, and deduplication signature).
    """
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        separators=["\n[/TABLE]\n", "\n\n", "\n- ", "\n", ". ", " ", ""],
    )

    markings = doc_record.get("content_markings", ["General"])
    markings_str = ", ".join(markings)
    filename = doc_record["original_filename"]
    doc_id = doc_record["id"]
    category_id = doc_record["category_id"]
    doc_meta = doc_record.get("doc_metadata", {})

    segments = _segment_document_with_pages(pages)
    lc_docs: List[Document] = []
    global_idx = 0

    for seg in segments:
        sec_title = seg["section"]
        page_num = seg["page"]
        body = seg["body"].strip()
        if not body:
            continue

        # Keep cohesive policy sections & tables intact up to chunk_size + 350 chars
        sub_texts = [body] if len(body) <= chunk_size + 350 else splitter.split_text(body)
        for sub in sub_texts:
            sub = sub.strip()
            if not sub:
                continue
            clauses = sorted(set(CLAUSE_CODE_RE.findall(sub)))
            sig = _compute_content_signature(sub, sec_title)
            enriched_text = f"[Document: {filename} | Section: {sec_title} | Marking: {markings_str}]\n{sub}"
            chunk_id = f"{doc_id}_p{page_num}_c{global_idx}"
            global_idx += 1

            lc_docs.append(
                Document(
                    page_content=enriched_text,
                    metadata={
                        "chunk_id": chunk_id,
                        "document_id": doc_id,
                        "filename": filename,
                        "category_id": category_id,
                        "category_name": category_name,
                        "page": int(page_num),
                        "section": sec_title[:240],
                        "clause_codes": ", ".join(clauses[:8]),
                        "content_markings": markings_str,
                        "is_supervised": "Supervised (Human Authorized)" in markings,
                        "is_ai_generated": "Intelligent (AI Generated)" in markings,
                        "is_general": "General" in markings,
                        "effective_date": doc_meta.get("effective_date", ""),
                        "document_code": doc_meta.get("document_code", ""),
                        "source_type": "document",
                        "content_signature": sig,
                        "raw_snippet": sub[:600],
                    },
                )
            )

    return lc_docs
