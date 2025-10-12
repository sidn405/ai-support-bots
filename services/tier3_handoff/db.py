# services/tier3_handoff/db.py
import os
from sqlalchemy import create_engine, text

DB_URL = os.getenv("DATABASE_URL")
engine = create_engine(DB_URL, future=True, pool_pre_ping=True)

DDL = """
CREATE TABLE IF NOT EXISTS agents (
  id SERIAL PRIMARY KEY,
  email TEXT UNIQUE NOT NULL,
  display_name TEXT NOT NULL,
  online BOOLEAN DEFAULT FALSE,
  active BOOLEAN DEFAULT TRUE,
  last_seen TIMESTAMPTZ DEFAULT now()
);

CREATE TABLE IF NOT EXISTS handoffs (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  company_id TEXT NOT NULL,
  user_id TEXT NOT NULL,
  status TEXT NOT NULL, -- pending | assigned | chatting | closed
  agent_id INTEGER REFERENCES agents(id),
  created_at TIMESTAMPTZ DEFAULT now(),
  updated_at TIMESTAMPTZ DEFAULT now(),
  subject TEXT,
  metadata JSONB DEFAULT '{}'::jsonb
);

CREATE TABLE IF NOT EXISTS messages (
  id BIGSERIAL PRIMARY KEY,
  handoff_id UUID REFERENCES handoffs(id) ON DELETE CASCADE,
  sender TEXT NOT NULL, -- 'user' | 'agent:<id>' | 'system'
  body TEXT NOT NULL,
  created_at TIMESTAMPTZ DEFAULT now()
);

-- helpful indexes
CREATE INDEX IF NOT EXISTS idx_handoffs_company_status ON handoffs(company_id, status);
CREATE INDEX IF NOT EXISTS idx_messages_handoff ON messages(handoff_id);
"""

def init_db():
    with engine.begin() as cx:
        # gen_random_uuid requires pgcrypto on some hosts; guard if missing:
        cx.execute(text("CREATE EXTENSION IF NOT EXISTS pgcrypto"))
        cx.execute(text(DDL))
