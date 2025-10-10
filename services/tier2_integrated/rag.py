from __future__ import annotations
import os
import math, json
from sqlalchemy import text
from .db import engine, USE_PGVECTOR
from .ingest import embed_chunks

USE_OPENAI = bool(os.getenv("OPENAI_API_KEY"))
if USE_OPENAI:
    from openai import OpenAI
    _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    _CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")

def _cosine(a, b):
    num = sum(x*y for x, y in zip(a, b))
    da = math.sqrt(sum(x*x for x in a)) or 1e-8
    db = math.sqrt(sum(y*y for y in b)) or 1e-8
    return num / (da * db)

def search_chunks(company_id: str, query: str, k: int = 6):
    qvec = embed_chunks([query])[0]
    if USE_PGVECTOR:
        rows = engine.execute(text("""
          SELECT d.url, d.title, c.text,
                 1 - (e.embedding <=> :qvec) AS score
          FROM web_embeddings e
          JOIN web_chunks c ON (c.doc_id=e.doc_id AND c.chunk_index=e.chunk_index)
          JOIN web_docs d ON (d.id=e.doc_id)
          WHERE d.company_id=:c
          ORDER BY e.embedding <=> :qvec
          LIMIT :k
        """), {"qvec": qvec, "c": company_id, "k": k}).mappings().all()
        return rows
    else:
        # brute-force over a capped set (good for dev/small sites)
        pool = engine.execute(text("""
          SELECT d.url, d.title, c.text, e.embedding
          FROM web_embeddings e
          JOIN web_chunks c ON (c.doc_id=e.doc_id AND c.chunk_index=e.chunk_index)
          JOIN web_docs d ON (d.id=e.doc_id)
          WHERE d.company_id=:c
          LIMIT :m
        """), {"c": company_id, "m": 5000}).mappings().all()
        scored = []
        for r in pool:
            emb = r["embedding"]
            if isinstance(emb, str):
                emb = json.loads(emb)
            score = _cosine(qvec, emb)
            scored.append({"url": r["url"], "title": r["title"], "text": r["text"], "score": score})
        scored.sort(key=lambda x: x["score"], reverse=True)
        return scored[:k]

def answer(company_id: str, question: str) -> dict:
    hits = search_chunks(company_id, question, k=6)
    if not hits:
        return {"answer": "I couldn’t find anything relevant in the website index.", "sources": []}
    if not USE_OPENAI:
        # No LLM: return top extract + source links
        best = hits[0]
        return {"answer": best["text"][:800] + " …", "sources": [{"title": h["title"], "url": h["url"]} for h in hits[:3]]}
    # Build a concise, cited answer
    context = "\n\n".join([f"[{i+1}] {h['text']}\n(Source: {h['url']})" for i, h in enumerate(hits[:6])])
    prompt = f"""You are a support assistant. Using ONLY the context below, answer the user briefly and include bracketed citations like [1], [2] that correspond to the sources.

Question: {question}

Context:
{context}

Rules:
- If the answer isn't in the context, say you don't know and suggest the closest relevant page.
- Be concise (<= 120 words).
"""
    msg = _client.chat.completions.create(
        model=_CHAT_MODEL,
        messages=[{"role":"user","content":prompt}],
        temperature=0.2,
    )
    text = msg.choices[0].message.content.strip()
    sources = [{"title": h["title"], "url": h["url"]} for h in hits[:3]]
    return {"answer": text, "sources": sources}
