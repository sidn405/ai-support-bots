from __future__ import annotations
import os, json
from pathlib import Path
from sqlalchemy import text
from .db import engine

def _load_brand_file(p: Path) -> dict:
    with p.open("r", encoding="utf-8") as f:
        return json.load(f)

def seed_from_brands(brands_dir: str | None = None, only_company: str | None = None, replace: bool = True):
    base = Path(brands_dir or "services/tier1_faq/brands")
    if only_company:
        files = [base / f"{only_company}.json"]
    else:
        files = sorted(base.glob("*.json"))
    report: list[dict] = []
    with engine.begin() as cx:
        for p in files:
            if not p.exists():
                continue
            cid = p.stem
            data = _load_brand_file(p)
            faqs = data.get("faqs", [])
            if replace:
                cx.execute(text("DELETE FROM faqs WHERE company_id=:c"), {"c": cid})
            for it in faqs:
                q = (it.get("q") or "").strip(); a = (it.get("a") or "").strip()
                if not q or not a:
                    continue
                cx.execute(text("INSERT INTO faqs (company_id, question, answer) VALUES (:c,:q,:a)"), {"c": cid, "q": q, "a": a})
            report.append({"company_id": cid, "count": len(faqs)})
    return report