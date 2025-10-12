from __future__ import annotations
import os, glob
import json
import logging
from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import JSONResponse, PlainTextResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from .db import init_db
from .retrieval import answer as retrieve_answer
from packages.core import ChatRequest, ChatResponse
from services.tier1_faq.app import brands  # reuse BrandStore + brand files for seeding
from fastapi import Body
from .crawl import crawl as crawl_site
from .ingest import reindex_company
from .rag import answer as rag_answer
from sqlalchemy import text as _sql_text
from .db import engine, USE_PGVECTOR

logger = logging.getLogger("tier2")

app = FastAPI(title="Tier 2 Integrated Bot", version="0.3.0")

# CORS from env
_origins_env = os.getenv("CORS_ORIGINS", "")
_origins = [o.strip() for o in _origins_env.split(",") if o.strip()]
if _origins:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_origins,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["*"],
    )

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")

BRANDS_DIR = os.getenv(
    "BRANDS_DIR",
    os.path.join(os.path.dirname(__file__), "..", "tier1_faq", "brands")
)

def _load_brands():
    out = {}
    for path in glob.glob(os.path.join(BRANDS_DIR, "*.json")):
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                cid = data.get("id") or data.get("company_id")  # your files use "id"
                if cid:
                    out[cid] = data
        except Exception:
            pass
    return out

brands = _load_brands()

@app.get("/debug/config", response_class=JSONResponse)
def debug_config():
    return {
        "has_database_url": bool(os.getenv("DATABASE_URL")),
        "use_pgvector": os.getenv("USE_PGVECTOR"),
    }
    
@app.get("/debug/admin", response_class=JSONResponse)
def debug_admin():
    return {"has_admin_key": bool(os.getenv("ADMIN_API_KEY"))}

@app.get("/debug/stats")
def debug_stats(company_id: str):
    with engine.begin() as cx:
        docs = cx.execute(_sql_text("SELECT COUNT(*) FROM web_docs WHERE company_id=:c"), {"c": company_id}).scalar() or 0
        chunks = cx.execute(_sql_text("""
            SELECT COUNT(*) FROM web_chunks WHERE doc_id IN (SELECT id FROM web_docs WHERE company_id=:c)
        """), {"c": company_id}).scalar() or 0
        embs = cx.execute(_sql_text("""
            SELECT COUNT(*) FROM web_embeddings WHERE doc_id IN (SELECT id FROM web_docs WHERE company_id=:c)
        """), {"c": company_id}).scalar() or 0
    return {"company_id": company_id, "docs": docs, "chunks": chunks, "embeddings": embs, "use_pgvector": USE_PGVECTOR}

@app.on_event("startup")
def _startup():
    init_db()

@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok"

@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest):
    m = retrieve_answer(payload.company_id, payload.message)
    if not m:
        # No company or no FAQs
        raise HTTPException(status_code=404, detail="Company not found or no FAQs.")
    # m is a Match object from best_faq_match
    return ChatResponse(answer=m.answer, company_id=payload.company_id, source_question=m.question, confidence=round(m.score, 3))

# ---- Admin: seed from Tier 1 brand JSONs into Postgres ----
class SeedRequest(BaseModel):
    brands_dir: str | None = None
    company_id: str | None = None  # seed one company if provided
    replace: bool = True  # delete existing rows for company before insert

@app.post("/admin/seed", response_class=JSONResponse)
def admin_seed(body: SeedRequest, x_api_key: str | None = Header(default=None)):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Admin disabled. Set ADMIN_API_KEY.")
    if x_api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    # Defer to the one-off script logic (imported lazily)
    from .seed import seed_from_brands

    report = seed_from_brands(brands_dir=body.brands_dir, only_company=body.company_id, replace=body.replace)
    return {"ok": True, "imported": report}

@app.post("/admin/crawl")
def admin_crawl(payload: dict = Body(...), x_api_key: str | None = Header(default=None)):
    if not ADMIN_API_KEY: raise HTTPException(status_code=403, detail="Admin disabled.")
    if x_api_key != ADMIN_API_KEY: raise HTTPException(status_code=401, detail="Unauthorized")
    company_id = payload.get("company_id"); url = payload.get("start_url")
    max_pages = int(payload.get("max_pages", 50))
    same_host_only = bool(payload.get("same_host_only", True))
    if not (company_id and url): raise HTTPException(400, "company_id and start_url required")
    report = crawl_site(company_id, url, max_pages=max_pages, same_host_only=same_host_only)
    return report

@app.post("/admin/reindex")
def admin_reindex(payload: dict = Body(...), x_api_key: str | None = Header(default=None)):
    if not ADMIN_API_KEY: raise HTTPException(status_code=403, detail="Admin disabled.")
    if x_api_key != ADMIN_API_KEY: raise HTTPException(status_code=401, detail="Unauthorized")
    company_id = payload.get("company_id")
    if not company_id: raise HTTPException(400, "company_id required")
    return reindex_company(company_id)

@app.post("/admin/reset_index")
def admin_reset_index(x_api_key: str | None = Header(default=None)):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Admin disabled.")
    if x_api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized")

    # Drop the chunk/embedding tables (they will be recreated with the current mode)
    with engine.begin() as cx:
        cx.execute(_sql_text("DROP TABLE IF EXISTS web_embeddings CASCADE"))
        cx.execute(_sql_text("DROP TABLE IF EXISTS web_chunks CASCADE"))

    # Recreate tables according to USE_PGVECTOR (JSONB when false)
    init_db()
    return {"ok": True, "mode": "pgvector" if USE_PGVECTOR else "jsonb"}

@app.post("/rag/ask")
def rag_ask(payload: dict = Body(...)):
    company_id = payload.get("company_id"); message = payload.get("message","")
    if not (company_id and message): raise HTTPException(400, "company_id and message required")
    result = rag_answer(company_id, message)
    return result

# ---- Debug: which integrations are wired (env present) ----
@app.get("/debug/integrations", response_class=JSONResponse)
def debug_integrations():
    present = {
        "shopify": bool(os.getenv("SHOPIFY_SHOP") and os.getenv("SHOPIFY_TOKEN")),
        "zendesk": bool(os.getenv("ZENDESK_SUBDOMAIN") and os.getenv("ZENDESK_EMAIL") and os.getenv("ZENDESK_TOKEN")),
        "hubspot": bool(os.getenv("HUBSPOT_KEY")),
        "database_url": bool(os.getenv("DATABASE_URL")),
    }
    return present