-- BookWise Cloudflare D1 Schema (v1)
-- Account tables preserve exact parity with src/api/store.py

CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    full_name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    created_at TEXT NOT NULL,
    dataset_reader_id INTEGER
);

CREATE TABLE IF NOT EXISTS sessions (
    token_digest TEXT PRIMARY KEY,
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS preferences (
    user_id INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
    author TEXT,
    title_contains TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS history (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    added_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);

CREATE TABLE IF NOT EXISTS ratings (
    user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    isbn TEXT NOT NULL,
    rating INTEGER NOT NULL CHECK (rating BETWEEN 1 AND 5),
    created_at TEXT NOT NULL,
    PRIMARY KEY (user_id, isbn)
);

CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id);

-- Compact catalog subset + guaranteed test/featured/explicit books
-- (No secondary indexes to stay well within D1 Free 100k rows-written/day cap)
CREATE TABLE IF NOT EXISTS catalog (
    isbn TEXT PRIMARY KEY,
    title TEXT,
    author TEXT,
    publisher TEXT,
    publication_year INTEGER,
    cover_url TEXT,
    title_search TEXT NOT NULL DEFAULT '',
    author_search TEXT NOT NULL DEFAULT '',
    isbn_search TEXT NOT NULL DEFAULT '',
    is_suspect INTEGER NOT NULL DEFAULT 0,
    popularity INTEGER NOT NULL DEFAULT 0
);

-- Precomputed recommendation metadata & real model artifact buckets
CREATE TABLE IF NOT EXISTS system_meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS json_artifacts (
    key TEXT PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS demographic_rankings (
    cohort_level TEXT NOT NULL,
    cohort_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    PRIMARY KEY (cohort_level, cohort_key)
);

-- Bucketed tables (user_id % 512 or fnv1a(isbn) % 512) keep every SQL statement < 60 KB
-- and initial D1 row writes < 25,000 while preserving real Book-Crossing model coverage.
CREATE TABLE IF NOT EXISTS mf_users_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS mf_items_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS item_cf_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reader_profiles_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS reader_history_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS content_similar_buckets (
    bucket INTEGER PRIMARY KEY,
    payload TEXT NOT NULL
);
