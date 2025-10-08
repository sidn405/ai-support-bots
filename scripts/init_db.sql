CREATE TABLE IF NOT EXISTS faqs (
    id SERIAL PRIMARY KEY,
    company_id TEXT NOT NULL,
    question TEXT NOT NULL,
    answer TEXT NOT NULL
);