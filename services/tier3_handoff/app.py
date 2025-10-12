# services/tier3_handoff/app.py
import os, uuid
from fastapi import FastAPI, HTTPException, Header, Form, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy import text
from .db import init_db, engine
from .handoff import pick_agent, append_message, load_transcript
from .adapters import mirror_ticket_create, mirror_ticket_update

ADMIN_API_KEY = os.getenv("ADMIN_API_KEY")
app = FastAPI(title="Tier-3 Handoff", version="1.0.0")

@app.on_event("startup")
def _startup():
    init_db()

def _require_admin(key: str | None):
    if not ADMIN_API_KEY:
        raise HTTPException(403, "Admin disabled.")
    if key != ADMIN_API_KEY:
        raise HTTPException(401, "Unauthorized")

@app.get("/healthz")
def health():
    return "ok"

# ---------- Agent admin ----------
class AgentUp(BaseModel):
    email: str
    display_name: str
    online: bool = True
    active: bool = True

@app.post("/admin/agents")
def upsert_agent(agent: AgentUp, x_api_key: str | None = Header(default=None)):
    _require_admin(x_api_key)
    with engine.begin() as cx:
        cx.execute(text("""
          INSERT INTO agents (email, display_name, online, active)
          VALUES (:e,:n,:o,:a)
          ON CONFLICT (email) DO UPDATE SET
            display_name=EXCLUDED.display_name,
            online=EXCLUDED.online,
            active=EXCLUDED.active,
            last_seen=now()
        """), {"e": agent.email, "n": agent.display_name, "o": agent.online, "a": agent.active})
    return {"ok": True}

@app.post("/admin/agents/status")
def agent_status(email: str = Form(...), online: bool = Form(...), key: str = Form(...)):
    _require_admin(key)
    with engine.begin() as cx:
        cx.execute(text("UPDATE agents SET online=:o, last_seen=now() WHERE email=:e"),
                   {"o": online, "e": email})
    return {"ok": True}

# ---------- Handoff core ----------
class HandoffReq(BaseModel):
    company_id: str
    user_id: str
    subject: str | None = None
    metadata: dict | None = None

@app.post("/handoff/request")
def request_handoff(req: HandoffReq):
    # create pending handoff
    hid = str(uuid.uuid4())
    with engine.begin() as cx:
        cx.execute(text("""
          INSERT INTO handoffs (id, company_id, user_id, status, subject, metadata)
          VALUES (:id,:c,:u,'pending',:s,:m)
        """), {"id": hid, "c": req.company_id, "u": req.user_id, "s": req.subject, "m": req.metadata or {}})
    # try assign immediately
    agent_id = pick_agent(req.company_id)
    if agent_id:
        with engine.begin() as cx:
            cx.execute(text("UPDATE handoffs SET status='assigned', agent_id=:a, updated_at=now() WHERE id=:h"),
                       {"a": agent_id, "h": hid})
    return {"handoff_id": hid, "status": "assigned" if agent_id else "pending", "agent_id": agent_id}

@app.post("/handoff/accept")
def accept_handoff(handoff_id: str = Form(...), agent_email: str = Form(...), key: str = Form(...)):
    _require_admin(key)
    with engine.begin() as cx:
        row = cx.execute(text("SELECT id FROM agents WHERE email=:e AND active=TRUE"), {"e": agent_email}).first()
        if not row: raise HTTPException(404, "Agent not found/active")
        cx.execute(text("""
          UPDATE handoffs SET status='chatting', agent_id=(SELECT id FROM agents WHERE email=:e), updated_at=now()
          WHERE id=:h
        """), {"e": agent_email, "h": handoff_id})
    return {"ok": True}

class Msg(BaseModel):
    handoff_id: str
    sender: str   # 'user' or 'agent:<email>'
    body: str

@app.post("/handoff/message")
def post_message(msg: Msg):
    # normalize sender
    s = msg.sender
    if not (s == "user" or s.startswith("agent:")):
        raise HTTPException(400, "sender must be 'user' or 'agent:<email>'")
    append_message(msg.handoff_id, s, msg.body)
    return {"ok": True}

@app.get("/handoff/state")
def state(handoff_id: str = Query(...)):
    with engine.begin() as cx:
        row = cx.execute(text("""
            SELECT id, company_id, user_id, status, agent_id, subject
            FROM handoffs WHERE id=:h
        """), {"h": handoff_id}).mappings().first()
    if not row: raise HTTPException(404, "handoff not found")
    transcript = load_transcript(handoff_id)
    return {"handoff": dict(row), "transcript": transcript}

@app.post("/handoff/close")
def close(handoff_id: str = Form(...), key: str = Form(...)):
    _require_admin(key)
    # Optionally mirror to a ticket:
    transcript = "\n".join(f"[{m['sender']}] {m['body']}" for m in load_transcript(handoff_id))
    with engine.begin() as cx:
        r = cx.execute(text("SELECT company_id, subject FROM handoffs WHERE id=:h"), {"h": handoff_id}).mappings().first()
        if not r: raise HTTPException(404, "handoff not found")
        mirror_ticket_create(r["company_id"], r["subject"] or "Chat transcript", transcript)
        cx.execute(text("UPDATE handoffs SET status='closed', updated_at=now() WHERE id=:h"), {"h": handoff_id})
    return {"ok": True}
