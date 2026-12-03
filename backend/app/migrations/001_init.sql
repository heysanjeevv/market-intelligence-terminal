-- 001_init: local cache & user data (SQLite; types chosen to port cleanly to PostgreSQL)
CREATE TABLE IF NOT EXISTS candles (
    provider TEXT NOT NULL,
    symbol   TEXT NOT NULL,
    tf       TEXT NOT NULL,
    ts       INTEGER NOT NULL,          -- bar open, epoch seconds UTC
    o REAL NOT NULL, h REAL NOT NULL, l REAL NOT NULL, c REAL NOT NULL,
    v INTEGER NOT NULL,
    adjusted INTEGER NOT NULL DEFAULT 1,
    PRIMARY KEY (provider, symbol, tf, ts)
);

CREATE TABLE IF NOT EXISTS quotes (
    provider TEXT NOT NULL,
    symbol TEXT NOT NULL,
    ltp REAL, prev_close REAL, volume INTEGER,
    exchange_ts REAL, received_ts REAL, mode TEXT,
    PRIMARY KEY (provider, symbol)
);

CREATE TABLE IF NOT EXISTS watchlists (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL UNIQUE,
    kind TEXT NOT NULL DEFAULT 'custom'   -- custom | sector | index
);

CREATE TABLE IF NOT EXISTS watchlist_items (
    watchlist_id INTEGER NOT NULL REFERENCES watchlists(id) ON DELETE CASCADE,
    symbol TEXT NOT NULL,
    position INTEGER NOT NULL,
    PRIMARY KEY (watchlist_id, symbol)
);

CREATE TABLE IF NOT EXISTS fundamentals (
    symbol TEXT PRIMARY KEY,
    payload_json TEXT NOT NULL,
    imported_at TEXT NOT NULL,
    source_note TEXT
);

CREATE TABLE IF NOT EXISTS score_history (
    symbol TEXT NOT NULL,
    as_of TEXT NOT NULL,
    score REAL,
    confidence REAL,
    breakdown_json TEXT,
    PRIMARY KEY (symbol, as_of)
);

CREATE TABLE IF NOT EXISTS news (
    id TEXT PRIMARY KEY,
    url TEXT NOT NULL,
    title TEXT NOT NULL,
    published_at TEXT,
    source TEXT,
    symbols TEXT,
    scope TEXT, category TEXT, tone TEXT,
    dedupe_key TEXT,
    first_seen TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS news_dedupe ON news(dedupe_key);

CREATE TABLE IF NOT EXISTS settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);
