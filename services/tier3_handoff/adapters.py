# services/tier3_handoff/adapters.py
import os

HUBSPOT_API_KEY = os.getenv("HUBSPOT_API_KEY")
ZENDESK_SUBDOMAIN = os.getenv("ZENDESK_SUBDOMAIN")
ZENDESK_EMAIL = os.getenv("ZENDESK_EMAIL")
ZENDESK_API_TOKEN = os.getenv("ZENDESK_API_TOKEN")

def mirror_ticket_create(company_id: str, subject: str, transcript: str) -> dict:
    # TODO: call your real adapters; keep a safe fallback so Tier-3 works without them.
    return {"ok": True, "ticket_id": None, "provider": None}

def mirror_ticket_update(ticket_id: str, body: str) -> dict:
    return {"ok": True}
