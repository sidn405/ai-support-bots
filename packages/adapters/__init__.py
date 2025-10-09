"""Concrete HTTP adapters for common systems (Tier 2+).


Env vars expected when wiring these in services/tier2_integrated/startup.py:


- Shopify: SHOPIFY_SHOP, SHOPIFY_TOKEN, (optional) SHOPIFY_API_VERSION
- Zendesk: ZENDESK_SUBDOMAIN, ZENDESK_EMAIL, ZENDESK_TOKEN
- HubSpot: HUBSPOT_KEY (Private App Access Token)
"""


from .shopify import ShopifyOrders
from .zendesk import ZendeskTickets
from .hubspot import HubSpotCRM


__all__ = ["ShopifyOrders", "ZendeskTickets", "HubSpotCRM"]