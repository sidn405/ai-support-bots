from sqlalchemy import text
from .db import engine
from packages.core.matching import best_faq_match
from typing import Optional, Dict, Any


def fetch_company(company_id: str) -> Optional[Dict[str, Any]]:
    # Build a Tier-1-like company dict from DB rows
    with engine.begin() as cx:
        rows = cx.execute(text("SELECT question, answer FROM faqs WHERE company_id=:c"), {"c": company_id}).mappings().all()
    if not rows:
        return None
    return {"name": company_id, "links": {}, "faqs": [{"q": r["question"], "a": r["answer"]} for r in rows], "patterns": []}


def answer(company_id: str, message: str):
    comp = fetch_company(company_id)
    if not comp:
        return None
    m = best_faq_match(comp, message)
    return m