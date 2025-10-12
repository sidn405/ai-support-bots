from __future__ import annotations
import os
import math, json
from sqlalchemy import text
from .db import engine, USE_PGVECTOR
from .ingest import embed_chunks
import re

USE_OPENAI = bool(os.getenv("OPENAI_API_KEY"))
if USE_OPENAI:
    from openai import OpenAI
    _client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
    _CHAT_MODEL = os.getenv("CHAT_MODEL", "gpt-4o-mini")
    
INTENT_BOOSTS = [
    (r"lost-purchase", 0.25),
    (r"out-of-disk-space", 0.20),
    (r"traktor-user-guide", 0.15),               # <- add
    (r"upload-file-errors|website-broken-after-import", 0.10),  # <- add
    (r"install-instructions|extension-user-guide", -0.12),      # downrank generic guides
    (r"what-to-do-when-getting-404-page-not-found-after-migration", 0.22),
    (r"premium-extensions-license|activate-license|activation", 0.18),
    (r"refund", 0.12),
    (r"increase-maximum-upload-file-size|increase-upload-limit|php-ini", 0.14),
    (r"stuck|timeout|server-timeout|504", 0.12),
]

def _intent_bonus(url: str) -> float:
    import re
    score = 0.0
    for pat, bonus in INTENT_BOOSTS:
        if re.search(pat, url, re.I):
            score += bonus
    return score
    
def _shorten(s: str, n: int = 350) -> str:
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[:n].rsplit(" ", 1)[0] + "…"

def _clean_url(u: str) -> str:
    u = re.sub(r"\?src=https?://[^ ]+", "", u)
    u = re.sub(r"/wp-content/webpc-passthru\.php.*", "", u)
    return u

PREFERRED_HOSTS = ("help.servmask.com", "servmask.com")

def _best_sources(hits, k=3):
    from urllib.parse import urlparse
    out, seen = [], set()
    for h in hits:
        url = _clean_url(h["url"])
        host = urlparse(url).hostname or ""
        if host not in PREFERRED_HOSTS: 
            continue
        if url in seen:
            continue
        seen.add(url)
        out.append({"title": h.get("title") or url, "url": url})
        if len(out) >= k: break
    # fallback if nothing matched preferred hosts
    if not out:
        for h in hits[:k]:
            url = _clean_url(h["url"])
            if url in seen: continue
            seen.add(url)
            out.append({"title": h.get("title") or url, "url": url})
    return out

def _cosine(a, b):
    num = sum(x*y for x, y in zip(a, b))
    da = math.sqrt(sum(x*x for x in a)) or 1e-8
    db = math.sqrt(sum(y*y for y in b)) or 1e-8
    return num / (da * db)

def _cosine(a, b):
    num = sum(x*y for x, y in zip(a, b))
    da = math.sqrt(sum(x*x for x in a)) or 1e-8
    db = math.sqrt(sum(y*y for y in b)) or 1e-8
    return num / (da * db)

def search_chunks(company_id: str, query: str, k: int = 6):
    qvec = embed_chunks([query])[0]

    if USE_PGVECTOR:
        sql = text("""
          SELECT d.url, d.title, c.text,
                 1 - (e.embedding <=> :qvec) AS score
          FROM web_embeddings e
          JOIN web_chunks c ON (c.doc_id=e.doc_id AND c.chunk_index=e.chunk_index)
          JOIN web_docs d ON (d.id=e.doc_id)
          WHERE d.company_id=:c
          ORDER BY e.embedding <=> :qvec
          LIMIT :k
        """)
        with engine.begin() as cx:
            rows = cx.execute(sql, {"qvec": qvec, "c": company_id, "k": k}).mappings().all()
        return rows

    # JSONB path (no pgvector)
    sql = text("""
      SELECT d.url, d.title, c.text, e.embedding
      FROM web_embeddings e
      JOIN web_chunks c ON (c.doc_id=e.doc_id AND c.chunk_index=e.chunk_index)
      JOIN web_docs d ON (d.id=e.doc_id)
      WHERE d.company_id=:c
      LIMIT :m
    """)
    with engine.begin() as cx:
        pool = cx.execute(sql, {"c": company_id, "m": 5000}).mappings().all()

    scored = []
    for r in pool:
        emb = r["embedding"]
        if isinstance(emb, str):
            emb = json.loads(emb)
        score = _cosine(qvec, emb) + _intent_bonus(r["url"])
        scored.append({"url": r["url"], "title": r["title"], "text": r["text"], "score": score})
    scored.sort(key=lambda x: x["score"], reverse=True)
    return scored[:k]

def answer(company_id: str, question: str) -> dict:
    hits = search_chunks(company_id, question, k=6)
    if not hits:
        return {"answer": "I couldn’t find anything relevant in the website index.", "sources": []}

    # Intent shortcuts (guaranteed URLs)
    q = question.lower()
    if "license" in q or "license key" in q or "lost purchase" in q:
        return {
            "answer": "Retrieve your license here → https://servmask.com/lost-purchase",
            "sources": [{"title":"Lost purchase","url":"https://servmask.com/lost-purchase"}],
        }
    if "out of disk" in q or ("disk" in q and "space" in q):
        return {
            "answer": "“Out of disk space” troubleshooting → https://help.servmask.com/knowledgebase/out-of-disk-space/",
            "sources": [{"title":"Out of disk space","url":"https://help.servmask.com/knowledgebase/out-of-disk-space/"}],
        }
    if "import" in q and ("fail" in q or "stuck" in q or "%" in q):
        return {
            "answer": (
                "Imports stalling are usually size/limits or a corrupted backup. "
                "1) Verify PHP limits (`upload_max_filesize`, `post_max_size`) exceed your backup size. "
                "2) Use Traktor to validate the backup file. "
                "3) If specific errors appear, check the Upload File Errors guide."
            ),
            "sources": [
                {"title":"Traktor user guide","url":"https://help.servmask.com/knowledgebase/traktor-user-guide/"},
                {"title":"Upload file errors","url":"https://help.servmask.com/knowledgebase/upload-file-errors/"},
            ],
        }
    if "404" in q and ("after" in q or "migration" in q or "import" in q):
        return {
            "answer": (
                "Fix 404s after migration by refreshing permalinks: WP Admin → Settings → Permalinks → Save (twice). "
                "If custom .htaccess rules exist, reapply them. See the full guide:"
            ),
            "sources": [
                {"title":"404 after migration","url":"https://help.servmask.com/knowledgebase/what-to-do-when-getting-404-page-not-found-after-migration/"},
            ],
        }

    # Premium license activation (extension not activating / key issues)
    if ("activate" in q or "activation" in q or "license" in q) and ("premium" in q or "extension" in q or "key" in q):
        return {
            "answer": (
                "To activate a premium extension: install the .zip, then activate it in WP Admin → Plugins. "
                "If the key is lost, retrieve it at the Lost Purchase page below."
            ),
            "sources": [
                {"title":"Lost purchase","url":"https://servmask.com/lost-purchase"},
                {"title":"Upload file errors (install .zip)","url":"https://help.servmask.com/knowledgebase/upload-file-errors/"},
            ],
        }

    # Refunds / cancellations policy
    if "refund" in q or "cancel" in q:
        return {
            "answer": (
                "For refunds or purchase questions, contact ServMask support with your order email and license ID. "
                "Refer to the support page:"
            ),
            "sources": [
                {"title":"Contact support","url":"https://servmask.com/contact-support"},
            ],
        }

    # Increase PHP upload/post limits
    if "upload_max_filesize" in q or "post_max_size" in q or ("increase" in q and "upload" in q):
        return {
            "answer": (
                "Increase PHP limits so they exceed your backup size. Update php.ini or hosting panel, then restart PHP: "
                "`upload_max_filesize` and `post_max_size` (and optionally `memory_limit`)."
            ),
            "sources": [
                {"title":"Increase maximum upload file size","url":"https://help.servmask.com/knowledgebase/increase-maximum-upload-file-size/"},
                {"title":"Upload file errors","url":"https://help.servmask.com/knowledgebase/upload-file-errors/"},
            ],
        }

    # Import stuck at 0% / 20% / 100% (timeouts, quotas, corrupted archive)
    if ("import" in q and ("stuck" in q or "%" in q or "timeout" in q)):
        return {
            "answer": (
                "Imports stalling are usually timeouts, limits, or a corrupted archive. "
                "1) Ensure PHP limits exceed archive size. 2) Validate the backup with Traktor. "
                "3) Check server/hosting timeouts."
            ),
            "sources": [
                {"title":"Traktor user guide","url":"https://help.servmask.com/knowledgebase/traktor-user-guide/"},
                {"title":"Upload file errors","url":"https://help.servmask.com/knowledgebase/upload-file-errors/"},
            ],
        }

    # Restore/import fails (site broken)
    if ("restore" in q or "import" in q) and ("fail" in q or "broken" in q or "white screen" in q):
        return {
            "answer": (
                "If the site is broken after import, reset permalinks, check .htaccess, and flush caches. "
                "Follow the step-by-step recovery guide:"
            ),
            "sources": [
                {"title":"Website broken after import","url":"https://help.servmask.com/knowledgebase/website-broken-after-import/"},
            ],
        }

    # Cloud storage quota / API limits (Dropbox/Google/OneDrive)
    if ("dropbox" in q or "google drive" in q or "onedrive" in q) and ("quota" in q or "limit" in q or "auth" in q or "permission" in q):
        return {
            "answer": (
                "Cloud exports/imports can fail due to provider quota or expired authorization. "
                "Re-auth the extension and confirm available storage/quota in your cloud account."
            ),
            "sources": [
                {"title":"Dropbox extension user guide","url":"https://help.servmask.com/knowledgebase/dropbox-extension-user-guide/"},
                {"title":"Google Drive extension user guide","url":"https://help.servmask.com/knowledgebase/google-drive-extension-user-guide/"},
            ],
        }

    if not USE_OPENAI:
        top = hits[0]
        return {"answer": _shorten(top["text"]), "sources": _best_sources(hits)}

    # LLM path with tighter instructions
    context = "\n\n".join(
        f"[{i+1}] {h['text']}\n(Source: {h['url']})" for i, h in enumerate(hits[:6])
    )
    prompt = f"""You are a ServMask support assistant. Using ONLY the context below, answer briefly (<= 90 words).
Include bracketed citations like [1], [2] that match the sources. Prefer pages that directly solve the user’s issue.
Avoid generic install/extension guides unless the question asks for them.

Question: {question}

Context:
{context}

Rules:
- If the answer is not in context, say you don’t know and suggest the closest relevant page.
- Be concise, action-oriented, and link to the exact article when obvious.
"""
    msg = _client.chat.completions.create(
        model=_CHAT_MODEL,
        messages=[{"role":"user","content":prompt}],
        temperature=0.2,
    )
    text = msg.choices[0].message.content.strip()
    return {"answer": text, "sources": _best_sources(hits)}
