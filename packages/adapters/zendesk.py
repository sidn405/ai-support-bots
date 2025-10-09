from __future__ import annotations
from typing import Any, Dict, Optional
import base64, os
from .http_client import HttpClient, HttpError

class ZendeskTickets:
    """
    Zendesk Support tickets adapter.
    Env: ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_TOKEN
    Auth: Basic with user "{email}/token" and API token as password.
    """
    def __init__(self, subdomain: Optional[str] = None, email: Optional[str] = None, token: Optional[str] = None):
        self.subdomain = subdomain or os.getenv("ZENDESK_SUBDOMAIN")
        self.email = email or os.getenv("ZENDESK_EMAIL")
        self.token = token or os.getenv("ZENDESK_TOKEN")
        if not (self.subdomain and self.email and self.token):
            raise ValueError("ZendeskTickets requires ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_TOKEN")
        base = f"https://{self.subdomain}.zendesk.com/api/v2"
        user = f"{self.email}/token".encode()
        basic = base64.b64encode(user + b":" + self.token.encode()).decode()
        self.http = HttpClient(base, headers={
            "Authorization": f"Basic {basic}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def create_ticket(self, payload: Dict[str, Any]) -> int:
        data = self.http.post_json("/tickets.json", json={"ticket": payload})
        tid = (data.get("ticket") or {}).get("id")
        if not tid:
            raise HttpError(500, f"Unexpected Zendesk ticket response: {data}")
        return int(tid)
