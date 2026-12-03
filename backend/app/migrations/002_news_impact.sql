-- 002: richer news rows (impact rating, reasons, source kind, company, epoch time)
ALTER TABLE news ADD COLUMN description TEXT;
ALTER TABLE news ADD COLUMN source_kind TEXT;
ALTER TABLE news ADD COLUMN company TEXT;
ALTER TABLE news ADD COLUMN published_ts REAL;
CREATE INDEX IF NOT EXISTS news_symbols_ts ON news(symbols, published_ts);
