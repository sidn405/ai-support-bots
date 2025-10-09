from __future__ import annotations
from typing import Any, Dict, Optional
import os
from .http_client import HttpClient, HttpError

class HubSpotCRM:
    """
    HubSpot CRM adapter (v3) using a Private App token.
    Env: HUBSPOT_KEY
    """
    def __init__(self, api_key: Optional[str] = None):
        self.api_key = api_key or os.getenv("HUBSPOT_KEY")
        if not self.api_key:
            raise ValueError("HubSpotCRM requires HUBSPOT_KEY (Private App token)")
        self.http = HttpClient(
            "https://api.hubapi.com",
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )

    def _search_contact_by_email(self, email: str) -> Optional[str]:
        payload = {
            "filterGroups": [{"filters": [{"propertyName": "email", "operator": "EQ", "value": email}]}],
            "properties": ["email", "firstname", "lastname"],
            "limit": 1,
        }
        data = self.http.post_json("/crm/v3/objects/contacts/search", json=payload)
        results = data.get("results", [])
        if not results: return None
        return results[0].get("id")

    def upsert_contact(self, email: str, properties: Dict[str, Any]) -> str:
        cid = self._search_contact_by_email(email)
        props = dict(properties); props["email"] = email
        if cid:
            data = self.http.patch_json(f"/crm/v3/objects/contacts/{cid}", json={"properties": props})
            return data.get("id", cid)
        data = self.http.post_json("/crm/v3/objects/contacts", json={"properties": props})
        return data.get("id")
