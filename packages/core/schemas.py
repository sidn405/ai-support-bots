from typing import Optional, List
from pydantic import BaseModel


class ChatRequest(BaseModel):
    company_id: str
    message: str
    user_id: Optional[str] = None


class ChatResponse(BaseModel):
    answer: str
    source_question: Optional[str] = None
    confidence: float = 0.0
    company_id: str


class FAQItem(BaseModel):
    q: str
    a: str