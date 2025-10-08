from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel
import os
from .db import init_db
from .retrieval import answer


app = FastAPI(title="Tier 2 Integrated Bot", version="0.2.0")


DB_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://user:pass@localhost:5432/support")
CRM_PROVIDER = os.getenv("CRM_PROVIDER", "hubspot")


class Message(BaseModel):
    company_id: str
    message: str
    user_id: str | None = None
    
@app.on_event("startup")
def _startup():
    init_db()
    
@app.get("/healthz", response_class=PlainTextResponse)
def healthz():
    return "ok"

@app.post("/chat")
def chat(msg: Message):
    m = answer(msg.company_id, msg.message)
    if not m:
        raise HTTPException(status_code=404, detail="Company not found or no FAQs.")
    return {"answer": m.answer, "company_id": msg.company_id, "source_question": m.question, "confidence": round(m.score, 3)}