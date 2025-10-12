# tier3_mock.py
from fastapi import FastAPI
from pydantic import BaseModel
import uvicorn, uuid, logging

app = FastAPI(title="Tier 3 Handoff Mock")
log = logging.getLogger("tier3")
store = {}  # handoff_id -> metadata

class Req(BaseModel):
    company_id: str
    user_id: str
    subject: str | None = None

class Msg(BaseModel):
    handoff_id: str
    sender: str
    body: str

@app.post("/handoff/request")
def handoff_request(r: Req):
    hid = str(uuid.uuid4())
    store[hid] = {"company_id": r.company_id, "user_id": r.user_id, "subject": r.subject, "messages": []}
    log.info("🆕 handoff %s  company=%s user=%s subject=%s", hid, r.company_id, r.user_id, r.subject)
    return {"handoff_id": hid}

@app.post("/handoff/message")
def handoff_message(m: Msg):
    (store.setdefault(m.handoff_id, {"messages": []})["messages"]).append({"sender": m.sender, "body": m.body})
    log.info("💬 %s %s: %s", m.handoff_id, m.sender, m.body)
    return {"ok": True}

if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=9090)
