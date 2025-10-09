# services/tier2_integrated/handlers.py
from .db import engine
from packages.core.matching import best_faq_match
from .startup import container  # adapters
from sqlalchemy import text

def handle_message(company_id: str, msg: str, user_email: str | None = None) -> dict:
    # Lookup FAQs (DB model for Tier 2, file model for Tier 1)
    with engine.begin() as cx:
        rows = cx.execute(text(
            "SELECT question, answer FROM faqs WHERE company_id=:c"
        ), {"c": company_id}).mappings().all()

    company = {
        "name": company_id,
        "links": {},  # can be pulled from a settings table if needed
        "faqs": [{"q": r["question"], "a": r["answer"]} for r in rows],
        "patterns": [],
    }

    m = best_faq_match(company, msg)
    if not m:
        return {"answer": "I couldn't find that. Want me to open a support ticket?"}

    # Light business logic → integrations
    if "order" in msg.lower() and user_email:
        try:
            order = container["orders"].find_latest_by_email(user_email)
            return {"answer": f"Latest order {order['name']} is {order['fulfillment_status']}."}
        except Exception:
            return {"answer": "I couldn’t find a recent order. Can you share the order #?"}

    if "ticket" in msg.lower():
        ticket_id = container["tickets"].create_ticket({
            "subject": f"[{company_id}] Chat request",
            "comment": {"body": msg},
            "requester": {"email": user_email} if user_email else None
        })
        return {"answer": f"Ticket created: #{ticket_id}. Our team will follow up by email."}

    return {"answer": m.answer, "source_question": m.question, "confidence": round(m.score, 3)}
