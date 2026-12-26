import re
from typing import Any, Dict, List


TOC_LINE_RE = re.compile(r"^\s*[•\-\*]?\s*\[Section\s+[^\]]+\]\(#section-[^\)]+\)\s*$", re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[•●▪]\s+")


def clean_page_text(raw_text: str) -> str:
    """
    Clean PDF/document text while preserving section headings, clause codes, financial symbols
    (₹, %, T+2), and paragraph boundaries. Removes Table of Contents anchor noise.
    """
    if not raw_text:
        return ""

    # Fix any lingering square rupee glyph artifacts before digits
    text = re.sub(r"■(?=\s*\d)", "₹", raw_text)
    text = text.replace("\u00a0", " ").replace("\r\n", "\n").replace("\r", "\n")

    cleaned_lines: List[str] = []
    skip_toc = False

    for line in text.split("\n"):
        stripped = line.strip()
        if not stripped:
            if cleaned_lines and cleaned_lines[-1] != "":
                cleaned_lines.append("")
            continue

        # Filter Table of Contents anchor block on page 1 so ToC lines don't pollute retrieval
        if stripped.lower() == "table of contents":
            skip_toc = True
            continue
        if skip_toc:
            if TOC_LINE_RE.match(stripped):
                continue
            skip_toc = False
        if TOC_LINE_RE.match(stripped):
            continue

        # Normalize bullet glyphs to clean markdown dash
        stripped = BULLET_RE.sub("- ", stripped)
        # Collapse multi-spaces inside a line without touching numbers
        stripped = re.sub(r"[ \t]{2,}", " ", stripped)
        # Remove bold markdown clutter while keeping readability
        stripped = stripped.replace("**", "")
        cleaned_lines.append(stripped)

    return "\n".join(cleaned_lines).strip()


def preprocess_pages(pages: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Clean extracted page texts and append structured table blocks cleanly."""
    processed: List[Dict[str, Any]] = []
    for p in pages:
        cleaned = clean_page_text(p.get("text", ""))
        tables = p.get("tables", [])
        if tables:
            # Append structured table blocks at end of page text with clear markers
            cleaned = (cleaned + "\n\n" + "\n\n".join(tables)).strip()
        processed.append(
            {
                "page": p["page"],
                "text": cleaned,
                "tables": tables,
            }
        )
    return processed
