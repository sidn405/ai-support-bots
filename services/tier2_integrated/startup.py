# services/tier2_integrated/startup.py
import os
from packages.adapters.shopify import ShopifyOrders
from packages.adapters.zendesk import ZendeskTickets
from packages.adapters.hubspot import HubSpotCRM

orders = ShopifyOrders(shop=os.getenv("SHOPIFY_SHOP"), token=os.getenv("SHOPIFY_TOKEN"))
tickets = ZendeskTickets(
    subdomain=os.getenv("ZENDESK_SUBDOMAIN"),
    email=os.getenv("ZENDESK_EMAIL"),
    token=os.getenv("ZENDESK_TOKEN"),
)
crm = HubSpotCRM(api_key=os.getenv("HUBSPOT_KEY"))

# register in a simple container for handlers to import
container = {"orders": orders, "tickets": tickets, "crm": crm}
