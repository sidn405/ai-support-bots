from sqlalchemy import create_engine, text
from sqlalchemy.orm import Session
import os

EMBED_DIM = int(os.getenv("EMBED_DIM", "1536"))  # text-embedding-3-small

DB_URL = os.getenv("DATABASE_URL")
engine = create_engine(DB_URL, future=True)

EMBED_DIM = int(os.getenv("EMBED_DIM", "1536"))
USE_PGVECTOR = os.getenv("USE_PGVECTOR", "true").lower() in ("1", "true", "yes")

WEB_SQL = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS web_docs (
  id SERIAL PRIMARY KEY,
  company_id TEXT NOT NULL,
  url TEXT UNIQUE NOT NULL,
  title TEXT,
  content TEXT NOT NULL,
  crawled_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS web_chunks (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  text TEXT NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS web_embeddings (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  embedding VECTOR({EMBED_DIM}) NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS web_embeddings_v_idx ON web_embeddings USING ivfflat (embedding vector_cosine_ops);
"""

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS faqs (
    id SERIAL PRIMARY KEY,
    company_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL
);
"""
WEB_SQL_PGVECTOR = f"""
CREATE EXTENSION IF NOT EXISTS vector;
CREATE TABLE IF NOT EXISTS web_docs (
  id SERIAL PRIMARY KEY,
  company_id TEXT NOT NULL,
  url TEXT UNIQUE NOT NULL,
  title TEXT,
  content TEXT NOT NULL,
  crawled_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS web_chunks (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  text TEXT NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
CREATE TABLE IF NOT EXISTS web_embeddings (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  embedding VECTOR({EMBED_DIM}) NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
CREATE INDEX IF NOT EXISTS web_embeddings_v_idx ON web_embeddings USING ivfflat (embedding vector_cosine_ops);
"""

WEB_SQL_PLAIN = """
CREATE TABLE IF NOT EXISTS web_docs (
  id SERIAL PRIMARY KEY,
  company_id TEXT NOT NULL,
  url TEXT UNIQUE NOT NULL,
  title TEXT,
  content TEXT NOT NULL,
  crawled_at TIMESTAMPTZ DEFAULT now()
);
CREATE TABLE IF NOT EXISTS web_chunks (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  text TEXT NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
-- store embeddings as JSON instead of pgvector
CREATE TABLE IF NOT EXISTS web_embeddings (
  doc_id INTEGER REFERENCES web_docs(id) ON DELETE CASCADE,
  chunk_index INT NOT NULL,
  embedding JSONB NOT NULL,
  PRIMARY KEY (doc_id, chunk_index)
);
"""

def init_db():
    with engine.begin() as cx:
        cx.execute(text(SCHEMA_SQL))
        cx.execute(text(WEB_SQL_PGVECTOR if USE_PGVECTOR else WEB_SQL_PLAIN))
