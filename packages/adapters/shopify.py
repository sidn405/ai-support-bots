from __future__ import annotations
from typing import Any, Dict, Optional
import os
from .http_client import HttpClient, HttpError

class ShopifyOrders:
    """
    Minimal Shopify Orders adapter (REST Admin API).
    Env: SHOPIFY_SHOP, SHOPIFY_TOKEN, SHOPIFY_API_VERSION (optional, default 2024-04)
    """
    def __init__(self, shop: Optional[str] = None, token: Optional[str] = None, api_version: Optional[str] = None):
        self.shop = shop or os.getenv("SHOPIFY_SHOP")
        self.token = token or os.getenv("SHOPIFY_TOKEN")
        self.api_version = api_version or os.getenv("SHOPIFY_API_VERSION") or "2024-04"
        if not self.shop or not self.token:
            raise ValueError("ShopifyOrders requires SHOPIFY_SHOP and SHOPIFY_TOKEN")
        base = f"https://{self.shop}.myshopify.com/admin/api/{self.api_version}"
        self.http = HttpClient(base, headers={
            "X-Shopify-Access-Token": self.token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        })

    def get_order(self, order_id: int | str) -> Dict[str, Any]:
        data = self.http.get_json(f"/orders/{order_id}.json")
        o = data.get("order") or data
        return {
            "id": o.get("id"),
            "name": o.get("name"),
            "email": o.get("email"),
            "created_at": o.get("created_at"),
            "financial_status": o.get("financial_status"),
            "fulfillment_status": o.get("fulfillment_status"),
            "current_total_price": o.get("current_total_price"),
        }

    def find_latest_by_email(self, email: str) -> Optional[Dict[str, Any]]:
        params = {"status": "any", "email": email, "limit": 5}
        data = self.http.get_json("/orders.json", params=params)
        orders = data.get("orders", [])
        if not orders: return None
        orders.sort(key=lambda x: x.get("created_at") or "", reverse=True)
        o = orders[0]
        return {
            "id": o.get("id"),
            "name": o.get("name"),
            "email": o.get("email"),
            "created_at": o.get("created_at"),
            "financial_status": o.get("financial_status"),
            "fulfillment_status": o.get("fulfillment_status"),
            "current_total_price": o.get("current_total_price"),
        }
