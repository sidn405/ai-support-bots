from __future__ import annotations
import time
from typing import Any, Dict, Optional
import httpx

class HttpError(RuntimeError):
    def __init__(self, status: int, body: Any):
        super().__init__(f"HTTP {status}: {body!r}")
        self.status = status
        self.body = body

class HttpClient:
    """Thin httpx wrapper with simple retries on 429/5xx."""
    def __init__(self, base_url: str, headers: Optional[Dict[str, str]] = None, timeout: float = 15.0):
        self.base_url = base_url.rstrip("/")
        self.headers = headers or {}
        self._client = httpx.Client(base_url=self.base_url, timeout=timeout)

    def _request(self, method: str, url: str, *, headers=None, params=None, json=None, data=None, retries: int = 2):
        h = dict(self.headers); 
        if headers: h.update(headers)
        resp = None
        for attempt in range(retries + 1):
            resp = self._client.request(method, url, headers=h, params=params, json=json, data=data)
            if resp.status_code in (429, 500, 502, 503, 504) and attempt < retries:
                time.sleep(0.5 * (attempt + 1))
                continue
            return resp
        return resp

    def get_json(self, url: str, *, params=None, headers=None):
        r = self._request("GET", url, params=params, headers=headers)
        if r.status_code >= 400: raise HttpError(r.status_code, r.text)
        return r.json()

    def post_json(self, url: str, *, json=None, headers=None):
        r = self._request("POST", url, json=json, headers=headers)
        if r.status_code >= 400: raise HttpError(r.status_code, r.text)
        return r.json()

    def patch_json(self, url: str, *, json=None, headers=None):
        r = self._request("PATCH", url, json=json, headers=headers)
        if r.status_code >= 400: raise HttpError(r.status_code, r.text)
        return r.json()
