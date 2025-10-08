from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
import os


DB_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://support:support@localhost:5432/support")
engine = create_engine(DB_URL, future=True)


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS faqs (
    id SERIAL PRIMARY KEY,
    company_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL
);
"""


def init_db():
    with engine.begin() as cx:
        cx.execute(text(SCHEMA_SQL))