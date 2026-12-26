import csv
import hashlib
import io
import json
import re
from pathlib import Path
from typing import Any, Dict, List, Tuple

import docx
import pdfplumber
import pymupdf


def compute_sha256(file_path: Path) -> str:
    h = hashlib.sha256()
    with open(file_path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _normalize_zapf_rupee_from_pymupdf_page(page: pymupdf.Page) -> str:
    """
    Reconstruct page text from PyMuPDF font spans so that ZapfDingbats placeholder glyphs
    (rendered as 'I' or '■' for the Indian Rupee symbol ₹) are accurately restored to '₹'
    without altering normal English text.
    """
    page_dict = page.get_text("dict")
    block_texts: List[str] = []
    for block in page_dict.get("blocks", []):
        if block.get("type", 0) != 0:
            continue
        lines_out: List[str] = []
        for line in block.get("lines", []):
            spans = line.get("spans", [])
            parts: List[str] = []
            for idx, span in enumerate(spans):
                txt = span.get("text", "")
                font = span.get("font", "")
                if "ZapfDingbats" in font and txt.strip() in {"I", "n", "■", "\u25a0", "\uf0a3"}:
                    # Check if next non-empty span starts with digits or currency value
                    next_txt = "".join(s.get("text", "") for s in spans[idx + 1 :]).lstrip()
                    if re.match(r"^[\d,]", next_txt):
                        parts.append("₹")
                        continue
                parts.append(txt)
            line_str = "".join(parts).rstrip()
            if line_str:
                lines_out.append(line_str)
        if lines_out:
            block_texts.append("\n".join(lines_out))
    return "\n".join(block_texts)


def _fix_pdfplumber_table_cell(cell: Any, has_zapf_rupee: bool) -> str:
    if cell is None:
        return ""
    text = str(cell).replace("\n", " ").strip()
    text = re.sub(r"\s+", " ", text)
    # Restore ₹ in cells where pdfplumber mapped ZapfDingbats rupee glyph to 'n' or '■' before digits
    if has_zapf_rupee:
        text = re.sub(r"(?:^|(?<=[\s(/]))[n■](?=\d)", "₹", text)
    else:
        text = re.sub(r"■(?=\s*\d)", "₹", text)
    return text


def _extract_tables_markdown(pdf_page: pdfplumber.page.Page) -> List[str]:
    """Extract tables via pdfplumber and serialize rows with column headers bound to every value."""
    has_zapf = any("ZapfDingbats" in c.get("fontname", "") for c in (pdf_page.chars or []))
    tables = pdf_page.extract_tables() or []
    serialized: List[str] = []
    for tbl in tables:
        cleaned_rows: List[List[str]] = []
        for row in tbl:
            cleaned = [_fix_pdfplumber_table_cell(c, has_zapf) for c in row]
            if any(cleaned):
                cleaned_rows.append(cleaned)
        if len(cleaned_rows) < 2:
            continue
        headers = cleaned_rows[0]
        row_lines: List[str] = []
        for r in cleaned_rows[1:]:
            pairs = []
            for idx, val in enumerate(r):
                hdr = headers[idx] if idx < len(headers) and headers[idx] else f"Column {idx + 1}"
                if val:
                    pairs.append(f"{hdr}: {val}")
            if pairs:
                row_lines.append(" | ".join(pairs))
        if row_lines:
            serialized.append("[TABLE]\n" + "\n".join(row_lines) + "\n[/TABLE]")
    return serialized


def _extract_doc_header_metadata(first_page_text: str) -> Dict[str, str]:
    meta: Dict[str, str] = {}
    patterns = {
        "document_code": r"Document Code:\s*(.+)",
        "effective_date": r"Effective Date:\s*(.+)",
        "issuing_authority": r"Issuing Authority:\s*(.+)",
        "classification": r"Classification:\s*(.+)",
    }
    for key, pat in patterns.items():
        m = re.search(pat, first_page_text, re.IGNORECASE)
        if m:
            meta[key] = m.group(1).strip()
    lines = [ln.strip() for ln in first_page_text.splitlines() if ln.strip()]
    if lines:
        meta["title"] = lines[0]
    return meta


def load_document(file_path: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    """
    Load .pdf, .md, .txt, .docx, .csv, or .json files into page-level structured records
    plus document-level metadata.
    """
    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"File not found: {file_path}")

    ext = path.suffix.lower()
    pages: List[Dict[str, Any]] = []
    doc_metadata: Dict[str, Any] = {"file_ext": ext, "filename": path.name}

    if ext == ".pdf":
        with pymupdf.open(str(path)) as mupdf_doc, pdfplumber.open(str(path)) as plumber_doc:
            for idx in range(len(mupdf_doc)):
                page_text = _normalize_zapf_rupee_from_pymupdf_page(mupdf_doc[idx])
                table_blocks: List[str] = []
                if idx < len(plumber_doc.pages):
                    table_blocks = _extract_tables_markdown(plumber_doc.pages[idx])
                if idx == 0:
                    doc_metadata.update(_extract_doc_header_metadata(page_text))
                pages.append(
                    {
                        "page": idx + 1,
                        "text": page_text,
                        "tables": table_blocks,
                    }
                )
    elif ext in {".md", ".markdown", ".txt", ".log"}:
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        pages.append({"page": 1, "text": raw_text, "tables": []})
    elif ext == ".docx":
        document = docx.Document(str(path))
        paragraphs = [p.text.strip() for p in document.paragraphs if p.text.strip()]
        table_blocks = []
        for tbl in document.tables:
            rows = [[cell.text.strip().replace("\n", " ") for cell in row.cells] for row in tbl.rows]
            if len(rows) >= 2:
                hdrs = rows[0]
                lines = []
                for r in rows[1:]:
                    pairs = [f"{hdrs[i] if i < len(hdrs) else f'Col {i+1}'}: {v}" for i, v in enumerate(r) if v]
                    if pairs:
                        lines.append(" | ".join(pairs))
                if lines:
                    table_blocks.append("[TABLE]\n" + "\n".join(lines) + "\n[/TABLE]")
        pages.append({"page": 1, "text": "\n".join(paragraphs), "tables": table_blocks})
    elif ext == ".csv":
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        reader = csv.reader(io.StringIO(raw_text))
        rows = list(reader)
        if rows:
            hdrs = rows[0]
            lines = [" | ".join(f"{hdrs[i] if i < len(hdrs) else f'Col {i+1}'}: {v}" for i, v in enumerate(r) if v) for r in rows[1:]]
            pages.append({"page": 1, "text": "\n".join(lines), "tables": []})
        else:
            pages.append({"page": 1, "text": raw_text, "tables": []})
    elif ext == ".json":
        raw_text = path.read_text(encoding="utf-8", errors="replace")
        try:
            obj = json.loads(raw_text)
            if isinstance(obj, list):
                lines = []
                for idx, item in enumerate(obj, 1):
                    if isinstance(item, dict):
                        lines.append(f"Item {idx}: " + " | ".join(f"{k}: {v}" for k, v in item.items()))
                    else:
                        lines.append(f"Item {idx}: {item}")
                formatted = "\n".join(lines)
            else:
                formatted = json.dumps(obj, indent=2, ensure_ascii=False)
        except Exception:
            formatted = raw_text
        pages.append({"page": 1, "text": formatted, "tables": []})
    else:
        raise ValueError(f"Unsupported file format '{ext}'. Supported: .pdf, .md, .txt, .docx, .csv, .json")

    doc_metadata["page_count"] = len(pages)
    return pages, doc_metadata
