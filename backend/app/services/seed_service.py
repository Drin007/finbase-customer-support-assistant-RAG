import shutil
from pathlib import Path
from typing import Dict, List

from app.config import settings
from app.database import db
from app.services.auth_service import hash_password
from app.services.document_loader import compute_sha256
from app.services.vector_store import vector_store_manager


DEFAULT_REDACTION_RULES = [
    {
        "id": "redact_pan",
        "name": "PAN Card Number",
        "pattern": r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
        "replacement": "[REDACTED-PAN]",
        "enabled": True,
    },
    {
        "id": "redact_aadhaar",
        "name": "Aadhaar Number (12-digit)",
        "pattern": r"\b\d{4}\s?\d{4}\s?\d{4}\b",
        "replacement": "[REDACTED-AADHAAR]",
        "enabled": True,
    },
    {
        "id": "redact_card",
        "name": "16-Digit Payment Card",
        "pattern": r"\b(?:\d{4}[-\s]?){3}\d{4}\b",
        "replacement": "[REDACTED-CARD]",
        "enabled": True,
    },
    {
        "id": "redact_phone",
        "name": "Personal Mobile Number (IN)",
        "pattern": r"(?<!1800-)\b(?:\+91[-\s]?)?[6-9]\d{9}\b",
        "replacement": "[REDACTED-PHONE]",
        "enabled": False,
    },
]


DEFAULT_PERSONAS = [
    {
        "id": "persona_support",
        "name": "FinBase Customer Support Agent",
        "role_title": "Empathetic Retail Banking Specialist",
        "tone": "Warm, clear, reassuring, and action-oriented",
        "response_style": "Concise bullet summary with exact figures and next steps",
        "system_instructions": (
            "Speak directly to the customer with clarity and empathy. Present the exact numerical policy values "
            "first, explain any conditions or exceptions clearly, and cite the exact policy section."
        ),
        "is_default": True,
    },
    {
        "id": "persona_auditor",
        "name": "Regulatory & Risk Auditor",
        "role_title": "Senior RBI & Banking Compliance Officer",
        "tone": "Formal, precise, clause-referenced, and conservative",
        "response_style": "Structured audit memo citing document codes and clauses",
        "system_instructions": (
            "Use formal compliance terminology. Quote exact clause numbers, statutory GST rules, "
            "and SLA limits verbatim. Highlight exclusions and escalation tiers explicitly."
        ),
        "is_default": False,
    },
    {
        "id": "persona_analyst",
        "name": "Concise Financial Analyst",
        "role_title": "Quantitative Policy Analyst",
        "tone": "Direct, numbers-first, zero fluff",
        "response_style": "Compact tabular or bullet breakdown",
        "system_instructions": (
            "Lead immediately with the exact numbers, rates, thresholds, and formulas. Keep prose minimal "
            "while ensuring every condition and edge case is accurately stated."
        ),
        "is_default": False,
    },
    {
        "id": "persona_executive",
        "name": "Executive Wealth Advisor",
        "role_title": "Private Banking Concierge",
        "tone": "Polished, consultative, high-trust",
        "response_style": "Executive summary with structured product comparisons",
        "system_instructions": (
            "Deliver a refined, high-clarity explanation tailored for discerning clients. Compare product tiers "
            "when relevant while remaining 100% bounded to retrieved knowledge base facts."
        ),
        "is_default": False,
    },
]


DEFAULT_COMPLIANCE_PROFILES = [
    {
        "id": "comp_rbi_standard",
        "name": "RBI FinTech Standard Disclosure",
        "description": "Strict grounded financial disclosure requiring source citations and zero unverified claims.",
        "strictness": "strict",
        "require_citations": True,
        "block_speculation": True,
        "mandatory_disclaimer": "Note: Information is provided strictly from official FinBase policy documents. Terms are subject to applicable RBI guidelines and taxes.",
        "rules": [
            "Cite exact document name and section/clause for every financial rate or fee.",
            "Explicitly mention GST or statutory applicability wherever stated in policy.",
            "Never speculate on loan approval, credit limits, or unstated product offerings.",
        ],
        "redaction_rules": DEFAULT_REDACTION_RULES[:3],
    },
    {
        "id": "comp_strict_pii",
        "name": "Strict PII Redaction & Zero-Advice",
        "description": "Enforces maximum PII masking and refuses personalized financial/investment advice.",
        "strictness": "strict",
        "require_citations": True,
        "block_speculation": True,
        "mandatory_disclaimer": "Compliance Notice: This response is informational only and does not constitute personalized investment or credit advice.",
        "rules": [
            "Mask any detected PAN, Aadhaar, card, or account identifiers.",
            "Do not recommend specific financial products; only state documented product terms.",
            "Abstain immediately if context relevance is insufficient.",
        ],
        "redaction_rules": DEFAULT_REDACTION_RULES,
    },
    {
        "id": "comp_internal_ops",
        "name": "Internal Operations & Audit SOP",
        "description": "Designed for internal agents querying private SOPs and dispute escalation matrices.",
        "strictness": "balanced",
        "require_citations": True,
        "block_speculation": True,
        "mandatory_disclaimer": "Internal Operational Reference — Verify customer KYC tier before executing dispute adjustments.",
        "rules": [
            "Include internal SLA timelines, response codes, and escalation levels when present.",
            "Flag conflicting or outdated clauses explicitly.",
        ],
        "redaction_rules": DEFAULT_REDACTION_RULES[:2],
    },
]


SAMPLE_CATEGORY_MAPPING = [
    {
        "filename": "sample_1.pdf",
        "name": "Fixed Deposits & Wealth",
        "description": "FinBase Fixed Deposits, Senior Citizen rates, premature withdrawal, TDS 15G/15H, Mutual Funds & Digital Gold.",
        "visibility": "public",
    },
    {
        "filename": "sample_2.pdf",
        "name": "Payments, UPI & Refunds",
        "description": "UPI limits, 24h PIN reset cooling period, failed transaction T+2 auto-reversal, ₹100/day compensation, and error codes.",
        "visibility": "public",
    },
    {
        "filename": "sample_3.pdf",
        "name": "Credit Cards",
        "description": "FinBase Neo, Luxe & Metal Credit Card fees, cashback, lounge access, MAD calculation, APR, and security controls.",
        "visibility": "public",
    },
    {
        "filename": "sample_4.pdf",
        "name": "Savings Accounts & Banking",
        "description": "Zero-balance Digital Savings Account rules, tiered interest slabs (3.5%-7%), IMPS/NEFT/RTGS, and ATM charges.",
        "visibility": "public",
    },
    {
        "filename": "sample_5.pdf",
        "name": "Personal Loans",
        "description": "Eligibility, CIBIL 720+, APR slabs, processing fees, part-prepayment, 3%/1.5% foreclosure charges, and NOC rules.",
        "visibility": "public",
    },
    {
        "filename": "sample_6.pdf",
        "name": "KYC, Compliance & Security",
        "description": "Minimum vs Full Video KYC, accepted OVDs, dormancy, Zero Liability fraud reporting, and AES-256/TLS 1.3 standards.",
        "visibility": "public",
    },
]


def seed_initial_workspace(build_indexes: bool = True) -> Dict[str, int]:
    """
    Seed initial Users, Personas, Compliance Profiles, and FinBase Sample Categories from data/samples/
    only when missing (idempotent).
    """
    if not db.list_users():
        db.create_user(
            {
                "username": "finbase_admin",
                "full_name": "FinBase Administrator",
                "password_hash": hash_password("Admin@123"),
                "role": "admin",
            }
        )
        db.create_user(
            {
                "username": "business_user",
                "full_name": "FinBase Business Analyst",
                "password_hash": hash_password("Business@123"),
                "role": "business",
            }
        )
        db.create_user(
            {
                "username": "basic_user",
                "full_name": "FinBase Customer",
                "password_hash": hash_password("Basic@123"),
                "role": "basic",
            }
        )

    created_personas = 0
    if not db.list_personas():
        for p in DEFAULT_PERSONAS:
            db.upsert_persona(p)
            created_personas += 1

    created_comp = 0
    if not db.list_compliance_profiles():
        for c in DEFAULT_COMPLIANCE_PROFILES:
            db.upsert_compliance_profile(c)
            created_comp += 1

    created_cats = 0
    indexed_cats = 0
    if not db.list_categories():
        sample_dir = Path(settings.SAMPLE_DIR)
        upload_dir = Path(settings.UPLOAD_DIR)
        for item in SAMPLE_CATEGORY_MAPPING:
            src_file = sample_dir / item["filename"]
            if not src_file.exists():
                continue
            cat = db.create_category(
                {
                    "name": item["name"],
                    "description": item["description"],
                    "visibility": item["visibility"],
                    "visible_business": True,
                    "visible_basic": True,
                    "auto_update_index": True,
                    "default_persona_id": "persona_support",
                    "compliance_profile_id": "comp_rbi_standard",
                    "redaction_rules": DEFAULT_REDACTION_RULES[:3],
                }
            )
            created_cats += 1
            cat_dir = upload_dir / cat["id"]
            cat_dir.mkdir(parents=True, exist_ok=True)
            dst_file = cat_dir / item["filename"]
            shutil.copy2(src_file, dst_file)
            doc_rec = db.add_document(
                {
                    "category_id": cat["id"],
                    "filename": item["filename"],
                    "original_filename": item["filename"],
                    "file_path": str(dst_file),
                    "file_ext": dst_file.suffix.lower(),
                    "file_size": dst_file.stat().st_size,
                    "sha256": compute_sha256(dst_file),
                    "content_markings": ["General"],
                    "index_status": "pending",
                }
            )
            if build_indexes and doc_rec:
                vector_store_manager.build_index(cat["id"])
                indexed_cats += 1

    return {
        "personas_created": created_personas,
        "compliance_created": created_comp,
        "categories_created": created_cats,
        "categories_indexed": indexed_cats,
    }
