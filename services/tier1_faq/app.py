from fastapi import FastAPI, HTTPException, Header
from fastapi.responses import HTMLResponse, PlainTextResponse, JSONResponse
from typing import Optional, Dict, Any, List
from packages.core import ChatRequest, ChatResponse, FAQItem, best_faq_match, BrandStore
import html as _html
import json
from pathlib import Path
import logging
logger = logging.getLogger("tier1")

app = FastAPI(title="Tier 1 Support Chatbot", version="1.0.0")
brands = BrandStore()


WIDGET_CSS = """
:root { --bg:#fff; --ink:#111; --brand:#2563eb; --muted:#f3f4f6; }  /* your brand hex */
*{box-sizing:border-box} body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.4 system-ui, -apple-system, Segoe UI, Roboto}
.container{max-width:360px;width:100%;height:520px;border:1px solid #e5e7eb;border-radius:16px;overflow:hidden;display:flex;flex-direction:column}
.header{padding:12px 14px;background:var(--brand);color:#fff;font-weight:700}
.messages{flex:1;overflow:auto;padding:12px;background:var(--muted)}
.msg{margin-bottom:10px}
.msg.user .bubble{background:#fff; margin-left:auto}
.msg.bot .bubble{background:#eef2ff}
.bubble{display:inline-block; padding:10px 12px; border-radius:12px; max-width:85%}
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
        logger.exception("Failed to list brand ids: %s", e)
        ids = []
    return {
        "service": "Tier 1 AI Customer Support Chatbot",
        "version": "1.0.0",
        "companies": ids,
        "docs": "/docs",
    }

@app.get("/debug/brands", response_class=JSONResponse)
def debug_brands():
    # Quick diagnostics endpoint
    base_dir = getattr(brands, "base_dir", None)
    base_dir_str = str(base_dir) if base_dir else "(unknown)"
    try:
        files = [p.name for p in base_dir.glob("*.json")]  # type: ignore[union-attr]
    except Exception as e:
        files = []
        logger.exception("Debug brands failed: %s", e)
    return {"base_dir": base_dir_str, "files": files}


@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok"

@app.get("/chat", response_model=ChatResponse)
def chat_get(company_id: str, message: str = ""):
    """Convenience GET for testing in a browser address bar."""
    payload = ChatRequest(company_id=company_id, message=message)
    return chat(payload)  # reuse the POST logic

@app.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest):
    company_id = payload.company_id.strip().lower()
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail=f"Unknown company_id '{company_id}'")


    user_msg = (payload.message or "").strip()
    if not user_msg:
        welcome = company.get("welcome", f"Hi! I’m the {company.get('bot_name','support')} bot.")
        return ChatResponse(answer=welcome, source_question=None, confidence=0.4, company_id=company_id)


    match = best_faq_match(company, user_msg)
    if not match:
        faq_link = company.get('links', {}).get('faq', 'https://example.com/faq')
        ans = f"I didn’t find an exact answer. Check our FAQs here: {faq_link}"
        return ChatResponse(answer=ans, source_question=None, confidence=0.2, company_id=company_id)


    return ChatResponse(answer=match.answer, source_question=match.question, confidence=round(match.score, 3), company_id=company_id)


@app.get("/widget", response_class=HTMLResponse)
def widget(company_id: str = "greenglow"):
    company = brands.get(company_id)
    if not company:
        raise HTTPException(status_code=404, detail="Unknown company_id")

    title = _html.escape(f"{company['name']} — Chat")
    bot_name = _html.escape(company.get("bot_name", "Support Bot"))
    company_id_js = json.dumps(company_id)  # safe for embedding in JS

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

  // fetch with timeout so UI never hangs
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

    # ensure UTF-8 to avoid mojibake in some browsers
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
    return PlainTextResponse(js, media_type="application/javascript; charset=utf-8")
    
# Admin endpoints (optional) — gated by ADMIN_API_KEY
import os
ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")


def _enforce_admin(key: Optional[str]):
    if not ADMIN_API_KEY:
        raise HTTPException(status_code=403, detail="Admin API disabled. Set ADMIN_API_KEY.")
    if key != ADMIN_API_KEY:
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