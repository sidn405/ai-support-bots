from __future__ import annotations

import os
import json
import logging
import html as _html
from typing import Optional, Dict, Any, List

from fastapi import FastAPI, HTTPException, Header, Request, Form, Query
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse

# Optional CORS (set CORS_ORIGINS="https://site1.com,https://site2.com")
try:
    from fastapi.middleware.cors import CORSMiddleware  # type: ignore
    _CORS_AVAILABLE = True
except Exception:
    _CORS_AVAILABLE = False

from packages.core import (
    ChatRequest,
    ChatResponse,
    FAQItem,
    best_faq_match,
    BrandStore,
)

logger = logging.getLogger("tier1")
logging.basicConfig(level=logging.INFO)

import httpx
TIER2_URL = os.getenv("TIER2_URL", "http://127.0.0.1:8080")  # your Tier-2 base URL

app = FastAPI(title="Tier 1 Support Chatbot", version="1.0.0")
brands = BrandStore()

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")

# Optional CORS configuration via env
if _CORS_AVAILABLE:
    _origins_env = os.getenv("CORS_ORIGINS", "")
    _origins = [o.strip() for o in _origins_env.split(",") if o.strip()]
    if _origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=_origins,
            allow_methods=["GET", "POST", "OPTIONS"],
            allow_headers=["*"],
        )

WIDGET_CSS = """
:root { --bg:#fff; --ink:#111; --brand:#2563eb; --muted:#f3f4f6; }
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.4 system-ui,-apple-system,Segoe UI,Roboto}
.container{max-width:360px;width:100%;height:520px;border:1px solid #e5e7eb;border-radius:16px;overflow:hidden;display:flex;flex-direction:column}
.header{padding:12px 14px;background:var(--brand);color:#fff;font-weight:700}
.messages{flex:1;overflow:auto;padding:12px;background:var(--muted)}
.msg{margin-bottom:10px}
.msg.user .bubble{background:#fff;margin-left:auto}
.msg.bot .bubble{background:#eef2ff}
.bubble{display:inline-block;padding:10px 12px;border-radius:12px;max-width:85%}
.form{display:flex;gap:8px;padding:10px;background:#fff;border-top:1px solid #e5e7eb}
input[type=text]{flex:1;padding:10px;border:1px solid #e5e7eb;border-radius:10px}
button{padding:10px 14px;border:0;border-radius:10px;background:var(--brand);color:#fff;cursor:pointer}
.small{opacity:.8;font-size:12px}
"""

@app.get("/", response_class=JSONResponse)
def root():
    try:
        ids = brands.list_ids()
    except Exception as e:
        logger.exception("Failed to list brands: %s", e)
        ids = []
    return {
        "service": "Tier 1 AI Customer Support Chatbot",
        "version": "1.0.0",
        "companies": ids,
        "docs": "/docs",
    }

@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok"

@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest):
    company_id = (payload.company_id or "").strip().lower()
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail=f"Unknown company_id '{company_id}'")

    user_msg = (payload.message or "").strip()
    if not user_msg:
        welcome = company.get("welcome", f"Hi! I’m the {company.get('bot_name','support')} bot.")
        return ChatResponse(answer=welcome, source_question=None, confidence=0.4, company_id=company_id)
      
    # If this brand has a search_url, call Tier-2 RAG first
    if user_msg and company.get("search_url"):
        try:
            with httpx.Client(timeout=8.0) as client:
                r = client.post(f"{TIER2_URL}/rag/ask", json={
                    "company_id": company_id,
                    "message": user_msg
                })
            if r.status_code == 200:
                data = r.json()
                ans = data.get("answer")
                sources = data.get("sources") or []
                if ans:
                    # Append short citations (top 3)
                    if sources:
                        cite = "  ".join(
                            f"[{i+1}] {s.get('title','')}: {s.get('url','')}"
                            for i, s in enumerate(sources[:3])
                        )
                        ans = f"{ans}\n\nSources: {cite}"
                    return ChatResponse(
                        answer=ans,
                        source_question=None,
                        confidence=0.7,
                        company_id=company_id,
                    )
        except Exception as e:
            logger.warning("RAG call failed: %s", e)
    # …then continue to FAQ matcher fallback below

    match = best_faq_match(company, user_msg)
    if not match:
        faq_link = company.get("links", {}).get("faq", "https://example.com/faq")
        ans = f"I didn’t find an exact answer. Check our FAQs here: {faq_link}"
        return ChatResponse(answer=ans, source_question=None, confidence=0.2, company_id=company_id)
      
    

    return ChatResponse(
        answer=match.answer,
        source_question=match.question,
        confidence=round(match.score, 3),
        company_id=company_id,
    )

# Optional: GET helper for quick browser testing
@app.get("/chat", response_model=ChatResponse)
def chat_get(company_id: str, message: str = ""):
    return chat(ChatRequest(company_id=company_id, message=message))

@app.get("/widget", response_class=HTMLResponse)
def widget(company_id: str = "greenglow"):
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Unknown company_id")
    title = _html.escape(f"{company['name']} — Chat")
    bot_name = _html.escape(company.get("bot_name", "Support Bot"))
    company_id_js = json.dumps(company_id)

    html_template = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{title}</title>
  <style>{WIDGET_CSS}</style>
</head>
<body>
  <div class="container">
    <div class="header">{bot_name} Support</div>
    <div id="messages" class="messages"></div>
    <div class="form">
      <input id="input" type="text" placeholder="Type your question..." />
      <button id="send">Send</button>
    </div>
    <div class="small" style="padding:8px 12px">Powered by Tier 1 • Company: {company_id}</div>
  </div>
  <script>
  const COMPANY_ID = {company_id_js};
  const $messages = document.getElementById('messages');
  const $input = document.getElementById('input');
  const $send = document.getElementById('send');

  function addMsg(text, who='bot') {{
    const wrap = document.createElement('div');
    wrap.className = 'msg ' + who;
    const bub = document.createElement('div');
    bub.className = 'bubble';
    bub.textContent = text;
    wrap.appendChild(bub);
    $messages.appendChild(wrap);
    $messages.scrollTop = $messages.scrollHeight;
  }}

  function fetchWithTimeout(url, opts = {{}}, timeoutMs = 6000){{
    const controller = new AbortController();
    const id = setTimeout(() => controller.abort(), timeoutMs);
    return fetch(url, {{...opts, signal: controller.signal}}).finally(() => clearTimeout(id));
  }}

  function greet(){{
    fetchWithTimeout('/chat', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ company_id: COMPANY_ID, message: '' }})
    }}, 6000)
      .then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP '+r.status)))
      .then(d => addMsg(d.answer ?? 'Hello!', 'bot'))
      .catch(err => {{
        addMsg('Hi! (offline mode) — couldn’t reach /chat: ' + String(err), 'bot');
        console.error('Greet failed:', err);
      }});
  }}

  $send.addEventListener('click', send);
  $input.addEventListener('keydown', (e) => {{ if (e.key === 'Enter') send(); }});

  function send(){{
    const text = $input.value.trim();
    if (!text) return;
    $input.value = '';
    addMsg(text, 'user');

    fetchWithTimeout('/chat', {{
      method: 'POST',
      headers: {{ 'Content-Type': 'application/json' }},
      body: JSON.stringify({{ company_id: COMPANY_ID, message: text }})
    }}, 10000)
      .then(r => r.ok ? r.json() : Promise.reject(new Error('HTTP '+r.status)))
      .then(d => addMsg(d.answer ?? '(no answer)', 'bot'))
      .catch(err => {{
        addMsg('Sorry, request failed: ' + String(err), 'bot');
        console.error('Send failed:', err);
      }});
  }}

  window.addEventListener('load', greet);
  </script>
</body>
</html>
""".format(
        title=title,
        WIDGET_CSS=WIDGET_CSS,
        bot_name=bot_name,
        company_id=_html.escape(company_id),
        company_id_js=company_id_js,
    )

    return HTMLResponse(html_template, media_type="text/html; charset=utf-8")

@app.get("/widget.js", response_class=PlainTextResponse)
def widget_js():
    js = r"""
(function(){
  const script = document.currentScript;
  const origin = script.getAttribute('data-origin') || (location.origin);
  const company = script.getAttribute('data-company') || 'greenglow';
  const width = script.getAttribute('data-width') || '360px';
  const height = script.getAttribute('data-height') || '520px';
  const iframe = document.createElement('iframe');
  iframe.src = origin + '/widget?company_id=' + encodeURIComponent(company);
  iframe.style.border = '0';
  iframe.style.width = width;
  iframe.style.height = height;
  iframe.style.borderRadius = '16px';
  iframe.allow = 'clipboard-read; clipboard-write';
  script.parentNode.insertBefore(iframe, script);
})();
"""
    return PlainTextResponse(js, media_type="application/javascript")

# ---------------------------
# Admin FAQ endpoints (JSON)
# ---------------------------

def _enforce_admin(x_api_key: Optional[str]):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Admin API disabled. Set ADMIN_API_KEY.")
    if x_api_key != ADMIN_API_KEY:
        raise HTTPException(status_code=401, detail="Unauthorized: invalid API key")

@app.get("/companies/{company_id}/faqs")
def list_faqs(company_id: str) -> List[FAQItem]:
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    return [FAQItem(**x) for x in company.get("faqs", [])]

@app.post("/companies/{company_id}/faqs")
def upsert_faqs(company_id: str, patch: Dict[str, Any], x_api_key: Optional[str] = Header(default=None)) -> List[FAQItem]:
    _enforce_admin(x_api_key)
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Company not found")
    faqs = patch.get("faqs", [])
    append = patch.get("append", False)

    if append:
        company.setdefault("faqs", [])
        company["faqs"].extend(faqs)
    else:
        company["faqs"] = faqs

    brands.put(company_id, company)
    return [FAQItem(**x) for x in company.get("faqs", [])]

# ===============================
# Admin Branding UI (browser form)
# ===============================

def _check_admin_key(query_key: str | None, header_key: str | None):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Admin API disabled. Set ADMIN_API_KEY.")
    if query_key == ADMIN_API_KEY or header_key == ADMIN_API_KEY:
        return
    raise HTTPException(status_code=401, detail="Unauthorized: invalid API key")

@app.get("/admin/brands", response_class=HTMLResponse)
def admin_list_brands(request: Request, key: str | None = Query(default=None)):
    header_key = request.headers.get("x-api-key")
    _check_admin_key(key, header_key)

    ids = brands.list_ids()
    items = "\n".join(
        f'<li><a href="/admin/brand?company_id={_html.escape(i)}&key={_html.escape(key or "")}">{_html.escape(i)}</a></li>'
        for i in ids
    )
    html_doc = """
<!doctype html>
<html><head><meta charset="utf-8"><title>Brands</title>
<style>body{font-family:system-ui,Segoe UI,Roboto;margin:20px} a{color:#2563eb;text-decoration:none} ul{line-height:1.9}</style>
</head><body>
  <h1>Brands</h1>
  <ul>
    {items}
  </ul>
  <p><a href="/">↩ API root</a></p>
</body></html>
""".format(items=items)
    return HTMLResponse(html_doc, media_type="text/html; charset=utf-8")


@app.get("/admin/brand", response_class=HTMLResponse)
def admin_brand_form(request: Request, company_id: str, key: str | None = Query(default=None)):
    header_key = request.headers.get("x-api-key")
    _check_admin_key(key, header_key)

    data = brands.get(company_id)
    if not data:
        raise HTTPException(status_code=404, detail="Company not found")

    name = _html.escape(data.get("name", company_id))
    bot_name = _html.escape(data.get("bot_name", "Support Bot"))
    welcome = _html.escape(data.get("welcome", "Hi! I’m your support bot."))
    search_url = _html.escape(data.get("search_url", ""))


    links_text = "\n".join(f"{k}: {v}" for k, v in (data.get("links") or {}).items())
    faqs_list = (data.get("faqs") or [])
    faqs_text = "\n".join(f"{it.get('q','')}::{it.get('a','')}" for it in faqs_list)
    patterns = data.get("patterns") or []
    patterns_text = "\n".join(f"{p[0]}::{p[1]}" for p in patterns)

    first_answer = ""
    for it in faqs_list:
        a = it.get("a")
        if a:
            first_answer = a
            break
    first_answer_js = json.dumps(first_answer)

    html_doc = """
<!doctype html>
<html>
<head>
  <meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Edit Brand — {company_id}</title>
  <style>
    body{{font-family:system-ui,Segoe UI,Roboto;margin:24px;}}
    input,textarea{{width:100%;padding:10px;border:1px solid #e5e7eb;border-radius:10px;}}
    label{{display:block;margin:14px 0 6px;font-weight:600;}}
    .row{{display:grid;grid-template-columns:1fr 1fr;gap:16px}}
    .actions{{margin-top:16px;display:flex;gap:10px;flex-wrap:wrap}}
    button{{padding:10px 14px;border:0;border-radius:10px;background:#2563eb;color:#fff;cursor:pointer}}
    .muted{{opacity:.8;font-size:12px}}
    .card{{max-width:980px}}
    .box{{min-height:72px;background:#f8fafc;border:1px solid #e5e7eb;border-radius:10px;padding:10px;white-space:pre-wrap}}
  </style>
</head>
<body>
  <div class="card">
  <h1>Edit Brand — {company_id}</h1>
  <form method="post" action="/admin/brand">
    <input type="hidden" name="company_id" value="{company_id}">
    <input type="hidden" name="key" value="{key}">

    <label>Company Name</label>
    <input name="name" value="{name}">

    <label>Bot Name</label>
    <input name="bot_name" value="{bot_name}">

    <label>Welcome Message</label>
    <label>Search URL (optional, site root for RAG crawl)</label>
    <input name="search_url" value="{search_url}" placeholder="https://help.servmask.com/knowledgebase/">

    <textarea name="welcome" rows="3">{welcome}</textarea>

    <div class="row">
      <div>
        <label>Links (one per line: key: value)</label>
        <textarea name="links_text" rows="8">{links_text}</textarea>
        <div class="muted">Placeholders like {{track}} or {{returns}} can be used in answers.</div>
      </div>
      <div>
        <label>FAQs (one per line: Question::Answer)</label>
        <textarea name="faqs_text" rows="8">{faqs_text}</textarea>
      </div>
    </div>

    <label>Patterns (optional, one per line: regex::answer)</label>
    <textarea name="patterns_text" rows="6">{patterns_text}</textarea>

    <h3 style="margin-top:22px">Live Placeholder Preview</h3>
    <div class="row">
      <div>
        <label>Answer template</label>
        <textarea id="preview_answer" rows="3" placeholder="Type an answer with {{track}}, {{returns}}, etc.">Track here → {{track}}.</textarea>
        <div class="actions" style="margin-top:8px">
          <button type="button" id="use_first">Use first FAQ answer</button>
        </div>
        <div class="muted">Rendered using current Links (left). Unset keys stay as {{key}}.</div>
      </div>
      <div>
        <label>Rendered preview</label>
        <div id="preview_render" class="box">(empty)</div>
        <div id="preview_missing" class="muted"></div>
      </div>
    </div>

    <div class="actions">
      <button type="submit">💾 Save</button>
      <a href="/admin/brands?key={key}"><button type="button">Cancel</button></a>
    </div>
  </form>
  <p class="muted">Tip: Use placeholders from Links in your answers, e.g. "Track here → {{track}}".</p>
  </div>

  <script>
  const FIRST_ANSWER = {first_answer_js};

  function parseLinks(text){{
    const obj = {{}};
    text.split(/\\r?\\n/).forEach(line=>{{
      line = line.trim();
      if(!line) return;
      const idx = line.indexOf(":");
      if(idx < 0) return;
      const k = line.slice(0, idx).trim();
      const v = line.slice(idx+1).trim();
      if(k) obj[k] = v;
    }});
    return obj;
  }}

  const $links = document.querySelector('textarea[name="links_text"]');
  const $answer = document.getElementById('preview_answer');
  const $out = document.getElementById('preview_render');
  const $miss = document.getElementById('preview_missing');
  const $useFirst = document.getElementById('use_first');

  function updatePreview(){{
    const links = parseLinks($links.value);
    const tpl = $answer.value || '';
    const re = /\\{{([a-zA-Z0-9_]+)\\}}/g; // matches {key}
    const missing = new Set();
    tpl.replace(re, (m,k)=>{{ if(!(k in links)) missing.add(k); return m; }});
    const rendered = tpl.replace(re, (m,k)=> (k in links ? links[k] : m));
    $out.textContent = rendered || '(empty)';
    $miss.textContent = missing.size ? ('Missing keys: ' + Array.from(missing).join(', ')) : '';
  }}

  if ($useFirst) {{
    if (!FIRST_ANSWER) {{
      $useFirst.disabled = true;
      $useFirst.title = 'No FAQs found for this brand.';
    }} else {{
      $useFirst.addEventListener('click', ()=>{
        $answer.value = FIRST_ANSWER;
        updatePreview();
      });
    }}
  }}

  $links.addEventListener('input', updatePreview);
  $answer.addEventListener('input', updatePreview);
  updatePreview();
  </script>
</body>
</html>
""".format(
        company_id=_html.escape(company_id),
        key=_html.escape(key or ""),
        name=name,
        bot_name=bot_name,
        welcome=welcome,
        links_text=_html.escape(links_text),
        faqs_text=_html.escape(faqs_text),
        search_url=search_url,
        patterns_text=_html.escape(patterns_text),
        first_answer_js=first_answer_js,
    )

    return HTMLResponse(html_doc, media_type="text/html; charset=utf-8")

@app.post("/admin/brand", response_class=HTMLResponse)
async def admin_brand_save(
    request: Request,
    company_id: str = Form(...),
    key: str | None = Form(default=None),
    name: str = Form(""),
    bot_name: str = Form("Support Bot"),
    welcome: str = Form("Hi! I’m your support bot."),
    links_text: str = Form(""),
    faqs_text: str = Form(""),
    search_url: str = Form(""),
    patterns_text: str = Form("")
):
    header_key = request.headers.get("x-api-key")
    _check_admin_key(key, header_key)

    data = brands.get(company_id) or {}

    # Parse "key: value" per line
    links: dict[str, str] = {}
    for raw in (links_text or "").splitlines():
        line = raw.strip()
        if not line or ":" not in line:
            continue
        k, v = line.split(":", 1)
        links[k.strip()] = v.strip()

    # Parse "Question::Answer" per line
    faqs: list[dict[str, str]] = []
    for raw in (faqs_text or "").splitlines():
        line = raw.strip()
        if not line or "::" not in line:
            continue
        q, a = line.split("::", 1)
        faqs.append({"q": q.strip(), "a": a.strip()})

    # Parse "regex::answer" per line
    patterns: list[list[str]] = []
    for raw in (patterns_text or "").splitlines():
        line = raw.strip()
        if not line or "::" not in line:
            continue
        rgx, ans = line.split("::", 1)
        patterns.append([rgx.strip(), ans.strip()])

    data.update({
        "name": name.strip() or data.get("name", company_id),
        "bot_name": bot_name.strip() or data.get("bot_name", "Support Bot"),
        "welcome": welcome.strip() or data.get("welcome", "Hi! I’m your support bot."),
        "links": links,
        "faqs": faqs,
        "search_url": search_url.strip(),
        "patterns": patterns,
    })

    brands.put(company_id, data)

    html_doc = """
<!doctype html>
<html><head><meta charset="utf-8"><title>Saved</title>
<meta http-equiv="refresh" content="1; url=/admin/brand?company_id={company_id}&key={key}">
<style>body{font-family:system-ui,Segoe UI,Roboto;margin:24px}</style>
</head><body>
  <h2>✅ Saved <code>{company_id}</code></h2>
  <p>Returning to editor… <a href="/admin/brand?company_id={company_id}&key={key}">Click here if not redirected</a>.</p>
</body></html>
""".format(company_id=_html.escape(company_id), key=_html.escape(key or ""))
    return HTMLResponse(html_doc, media_type="text/html; charset=utf-8")
