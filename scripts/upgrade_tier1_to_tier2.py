"""Migrate Tier 1 brand JSON FAQs into Tier 2 database (Postgres).
Set DATABASE_URL, then run:
python scripts/upgrade_tier1_to_tier2.py services/tier1_faq/brands
"""
import json, os, sys
from pathlib import Path
from sqlalchemy import create_engine, text


DB = os.getenv("DATABASE_URL")
if not DB:
    print("Set DATABASE_URL env var.")
    sys.exit(1)
engine = create_engine(DB)


brands_dir = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("services/tier1_faq/brands")


with engine.begin() as cx:
    cx.execute(text("""
    CREATE TABLE IF NOT EXISTS faqs (
        id SERIAL PRIMARY KEY,
        company_id TEXT NOT NULL,
        question TEXT NOT NULL,
        answer TEXT NOT NULL
    );
    """))


    for fp in brands_dir.glob("*.json"):
        company_id = fp.stem
        data = json.loads(fp.read_text("utf-8"))
        for item in data.get("faqs", []):
            cx.execute(text("INSERT INTO faqs(company_id, question, answer) VALUES (:c, :q, :a)"),
                        {"c": company_id, "q": item["q"], "a": item["a"]})
        print(f"Imported {company_id}")


print("✅ Migration complete.")