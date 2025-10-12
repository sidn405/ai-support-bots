from __future__ import annotations
import os, math
import json
from .db import engine, EMBED_DIM, USE_PGVECTOR
from typing import List, Tuple
import re
from bs4 import BeautifulSoup
from sqlalchemy import text
from .db import engine, EMBED_DIM
from urllib.parse import urlparse
try:
    import tiktoken as _tiktoken
except Exception:
    _tiktoken = None

_IMG_PASSTHRU = re.compile(r"/wp-content/webpc-passthru", re.I)

USE_OPENAI = bool(os.getenv("OPENAI_API_KEY"))
if USE_OPENAI:
    from openai import OpenAI
    _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    _MODEL = os.getenv("EMBED_MODEL", "text-embedding-3-small")
    
ALLOWED_HOSTS = {"help.servmask.com", "servmask.com"}
ALLOWED_PREFIXES = (
    "/knowledgebase/",             # docs
    "/lost-purchase",              # license recovery
    "/contact-support",            # support form
)
DENY_SUBSTR = (
    "/wp-content/webpc-passthru",  # image passthrough
    "/tag/", "/category/", "/feed", "/page/", "/amp/",
    "/faq/frequently-asked-questions/",  # index page is too generic
    "/knowledgebase/contacting-support/",
)

def _url_ok(u: str) -> bool:
    p = urlparse(u)
    if p.scheme not in ("http","https"): return False
    if p.hostname not in ALLOWED_HOSTS: return False
    if any(s in u for s in DENY_SUBSTR): return False
    if p.hostname == "help.servmask.com":
        return any(p.path.startswith(pref) for pref in ALLOWED_PREFIXES)
    # root domain: allow only explicit paths
    return p.path in ("/lost-purchase", "/contact-support")

def _extract_readable_text(html: str) -> str:
    soup = BeautifulSoup(html, "html.parser")

    # remove noisy blocks
    for sel in [
        "script","style","noscript","header","footer","nav","aside",
        ".site-footer",".site-header",".banner",".hero",".breadcrumbs",".page-meta"
    ]:
        for el in soup.select(sel):
            el.decompose()

    # kill images / image-only links and passthru anchors
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if _IMG_PASSTHRU.search(href) or href.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".gif")):
            a.decompose()

    # collapse whitespace
    text = soup.get_text(separator=" ", strip=True)
    text = re.sub(r"\s+", " ", text)
    return text[:200000]  # guardrail

def _chunk(text: str, max_tokens: int = 500, overlap: int = 100):
    # Prefer tiktoken; else approximate 4 chars ≈ 1 token
    if _tiktoken:
        enc = _tiktoken.get_encoding("cl100k_base")
        toks = enc.encode(text)
        out, i = [], 0
        step = max_tokens - overlap
        while i < len(toks):
            piece = toks[i:i+max_tokens]
            out.append(enc.decode(piece))
            i += max(1, step)
        return out
    # Fallback: char-based
    approx = max_tokens * 4
    step = max(1, approx - overlap * 4)
    return [text[i:i+approx] for i in range(0, len(text), step)]


def embed_chunks(chunks):
    if not USE_OPENAI:
        import hashlib
        out = []
        for ch in chunks:
            h = hashlib.sha256(ch.encode("utf-8")).digest()
            # deterministic pseudo-vector of floats in [0,1)
            vec = [h[i % len(h)] / 255.0 for i in range(EMBED_DIM)]
            out.append(vec)
        return out
    resp = _client.embeddings.create(model=_MODEL, input=chunks)
    return [d.embedding for d in resp.data]


def reindex_company(company_id: str, max_docs: int = 200):
    with engine.begin() as cx:
        docs = cx.execute(text(
            "SELECT id, content FROM web_docs WHERE company_id=:c ORDER BY crawled_at DESC LIMIT :n"
        ), {"c": company_id, "n": max_docs}).fetchall()

        # wipe existing
        cx.execute(text("""
          DELETE FROM web_embeddings USING web_chunks
          WHERE web_embeddings.doc_id=web_chunks.doc_id
            AND web_embeddings.chunk_index=web_chunks.chunk_index
            AND web_chunks.doc_id IN (SELECT id FROM web_docs WHERE company_id=:c)
        """), {"c": company_id})
        cx.execute(text("DELETE FROM web_chunks WHERE doc_id IN (SELECT id FROM web_docs WHERE company_id=:c)"),
                   {"c": company_id})

        for doc_id, content in docs:
            chunks = _chunk(content)
            embeds = embed_chunks(chunks)
            for idx, (ch, vec) in enumerate(zip(chunks, embeds)):
                cx.execute(text("INSERT INTO web_chunks (doc_id, chunk_index, text) VALUES (:d,:i,:t)"),
                        {"d": doc_id, "i": idx, "t": ch})
                if USE_PGVECTOR:
                    cx.execute(text("INSERT INTO web_embeddings (doc_id, chunk_index, embedding) VALUES (:d,:i,:e)"),
                            {"d": doc_id, "i": idx, "e": vec})
                else:
                    cx.execute(text("INSERT INTO web_embeddings (doc_id, chunk_index, embedding) VALUES (:d,:i,:e)"),
                            {"d": doc_id, "i": idx, "e": json.dumps(vec)})

    return {"docs_indexed": len(docs)}
