# services/tier3_handoff/models.py
from dataclasses import dataclass
from typing import Optional, Any

@dataclass
class Handoff:
    id: str
    company_id: str
    user_id: str
    status: str
    agent_id: Optional[int]
    subject: Optional[str]
    metadata: Any
