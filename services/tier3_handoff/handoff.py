# services/tier3_handoff/handoff.py
from sqlalchemy import text
from .db import engine

def pick_agent(company_id: str) -> int | None:
    # basic: online + active, round-robin by least recent assignment
    sql = text("""
      SELECT a.id
      FROM agents a
      WHERE a.active = TRUE AND a.online = TRUE
      ORDER BY a.last_seen DESC NULLS LAST
      LIMIT 1
    """)
    with engine.begin() as cx:
      row = cx.execute(sql).first()
      return row[0] if row else None

def append_message(handoff_id: str, sender: str, body: str):
    with engine.begin() as cx:
        cx.execute(text("""
          INSERT INTO messages (handoff_id, sender, body) VALUES (:h,:s,:b)
        """), {"h": handoff_id, "s": sender, "b": body})
        cx.execute(text("UPDATE handoffs SET updated_at=now() WHERE id=:h"), {"h": handoff_id})

def load_transcript(handoff_id: str, limit: int = 200):
    with engine.begin() as cx:
        rows = cx.execute(text("""
          SELECT sender, body, created_at FROM messages
          WHERE handoff_id=:h ORDER BY id ASC LIMIT :n
        """), {"h": handoff_id, "n": limit}).mappings().all()
    return [{"sender": r["sender"], "body": r["body"], "at": r["created_at"].isoformat()} for r in rows]
