"""SQLite storage with a tiny forward-only migration runner."""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from .providers.base import Candles

MIGRATIONS = Path(__file__).parent / "migrations"


class Store:
    def __init__(self, path: str):
        self.path = path
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(path, check_same_thread=False)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.lock = threading.Lock()
        self.migrate()

    def migrate(self) -> list[str]:
        with self.lock:
            self.conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY, applied_at TEXT)")
            done = {r[0] for r in self.conn.execute("SELECT name FROM schema_migrations")}
            applied = []
            for f in sorted(MIGRATIONS.glob("*.sql")):
                if f.name in done:
                    continue
                self.conn.executescript(f.read_text())
                self.conn.execute("INSERT INTO schema_migrations VALUES (?, ?)",
                                  (f.name, datetime.now(timezone.utc).isoformat()))
                applied.append(f.name)
            self.conn.commit()
            return applied

    # ---- candles (incremental cache) ----
    def last_candle_ts(self, provider: str, symbol: str, tf: str) -> int | None:
        r = self.conn.execute("SELECT MAX(ts) FROM candles WHERE provider=? AND symbol=? AND tf=?",
                              (provider, symbol, tf)).fetchone()
        return r[0]

    def upsert_candles(self, provider: str, c: Candles) -> None:
        rows = [(provider, c.symbol, c.tf, int(t), float(o), float(h), float(l), float(cl), int(v), int(c.adjusted))
                for t, o, h, l, cl, v in zip(c.t, c.o, c.h, c.l, c.c, c.v)]
        with self.lock:
            self.conn.executemany("INSERT OR REPLACE INTO candles VALUES (?,?,?,?,?,?,?,?,?,?)", rows)
            self.conn.commit()

    def load_candles(self, provider: str, symbol: str, tf: str, bars: int) -> Candles | None:
        rows = self.conn.execute(
            "SELECT ts,o,h,l,c,v FROM (SELECT * FROM candles WHERE provider=? AND symbol=? AND tf=? "
            "ORDER BY ts DESC LIMIT ?) ORDER BY ts", (provider, symbol, tf, bars)).fetchall()
        if not rows:
            return None
        a = np.array(rows, dtype=float)
        return Candles(symbol, tf, a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4],
                       a[:, 5].astype(np.int64), source=provider, mode="cache")

    # ---- watchlists ----
    def watchlists(self) -> list[dict]:
        out = []
        for wid, name, kind in self.conn.execute("SELECT id,name,kind FROM watchlists ORDER BY id"):
            syms = [r[0] for r in self.conn.execute(
                "SELECT symbol FROM watchlist_items WHERE watchlist_id=? ORDER BY position", (wid,))]
            out.append({"id": wid, "name": name, "kind": kind, "symbols": syms})
        return out

    def save_watchlist(self, name: str, symbols: list[str], kind: str = "custom") -> dict:
        with self.lock:
            cur = self.conn.execute("SELECT id FROM watchlists WHERE name=?", (name,)).fetchone()
            if cur:
                wid = cur[0]
                self.conn.execute("DELETE FROM watchlist_items WHERE watchlist_id=?", (wid,))
            else:
                wid = self.conn.execute("INSERT INTO watchlists(name,kind) VALUES (?,?)", (name, kind)).lastrowid
            self.conn.executemany("INSERT OR IGNORE INTO watchlist_items VALUES (?,?,?)",
                                  [(wid, s, i) for i, s in enumerate(symbols)])
            self.conn.commit()
        return {"id": wid, "name": name, "kind": kind, "symbols": symbols}

    def delete_watchlist(self, wid: int) -> None:
        with self.lock:
            self.conn.execute("DELETE FROM watchlists WHERE id=?", (wid,))
            self.conn.commit()

    # ---- fundamentals ----
    def save_fundamentals(self, symbol: str, payload: dict, note: str = "") -> None:
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO fundamentals VALUES (?,?,?,?)",
                              (symbol, json.dumps(payload), datetime.now(timezone.utc).isoformat(), note))
            self.conn.commit()

    def load_fundamentals(self, symbol: str) -> tuple[dict, str] | None:
        r = self.conn.execute("SELECT payload_json, imported_at FROM fundamentals WHERE symbol=?", (symbol,)).fetchone()
        return (json.loads(r[0]), r[1]) if r else None

    def save_score(self, symbol: str, as_of: str, score: float | None, conf: float, breakdown: dict) -> None:
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO score_history VALUES (?,?,?,?,?)",
                              (symbol, as_of, score, conf, json.dumps(breakdown)))
            self.conn.commit()

    def score_history(self, symbol: str) -> list[dict]:
        return [{"as_of": a, "score": s, "confidence": c} for a, s, c in self.conn.execute(
            "SELECT as_of, score, confidence FROM score_history WHERE symbol=? ORDER BY as_of", (symbol,))]

    # ---- news ----
    def upsert_news(self, items: list[dict]) -> int:
        rows = [(i["id"], i["url"], i["title"], None, i.get("source"), ",".join(i.get("symbols", [])), None, None, None, None,
                 datetime.now(timezone.utc).isoformat(), i.get("description"), i.get("source_kind"), i.get("company"), i.get("published_ts"))
                for i in items]
        with self.lock:
            cur = self.conn.executemany(
                "INSERT OR IGNORE INTO news (id,url,title,published_at,source,symbols,scope,category,tone,dedupe_key,first_seen,"
                "description,source_kind,company,published_ts) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)", rows)
            self.conn.commit()
            return cur.rowcount

    def news_for(self, symbol: str, since_ts: float) -> list[dict]:
        q = ("SELECT id,url,title,source,symbols,description,source_kind,company,published_ts FROM news "
             "WHERE (','||symbols||',') LIKE ? AND COALESCE(published_ts,0) >= ? ORDER BY published_ts DESC LIMIT 200")
        cols = ["id", "url", "title", "source", "symbols", "description", "source_kind", "company", "published_ts"]
        return [dict(zip(cols, r)) | {"symbols": (r[4] or "").split(",")} for r in self.conn.execute(q, (f"%,{symbol},%", since_ts))]

    # ---- settings (non-secret only) ----
    def get_setting(self, key: str, default=None):
        r = self.conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
        return json.loads(r[0]) if r else default

    def set_setting(self, key: str, value) -> None:
        with self.lock:
            self.conn.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, json.dumps(value)))
            self.conn.commit()
