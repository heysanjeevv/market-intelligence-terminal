"""Zerodha Kite Connect adapter — EXPERIMENTAL.

Status: implemented against the public Kite Connect v3 REST docs, covered by mocked tests, but NOT
verified against a live account. Licensing: Kite Connect data is for the account holder's personal
use; do not redistribute it.

Secrets come from the OS keychain (service "market-intelligence-terminal"):
  kite_api_key, kite_access_token   (the access token expires daily; generate it via Kite login)

Streaming: this adapter POLLS /quote (≈1 req/s limit) instead of using the binary KiteTicker
WebSocket. Quotes are therefore up to `poll_interval` seconds old and are labelled with the
exchange's own last-trade timestamp so freshness checks stay honest.
"""
from __future__ import annotations

import asyncio
import csv
import io
import time
from datetime import datetime, timedelta
from typing import AsyncIterator

import httpx
import numpy as np

from ..analytics.resample import resample_calendar, resample_intraday
from ..security import get_secret
from ..sessions import IST
from .base import Candles, MarketDataProvider, ProviderError, Quote

BASE = "https://api.kite.trade"
INTERVAL = {"1m": ("minute", 30), "5m": ("5minute", 90), "15m": ("15minute", 180), "1h": ("60minute", 365), "1d": ("day", 2000)}
INDEX_ALIASES = {"NIFTY FIN SERVICE": "NIFTY FIN SERVICE", "NIFTY SMLCAP 100": "NIFTY SMLCAP 100"}


class RateLimiter:
    def __init__(self, per_second: float):
        self.min_gap = 1.0 / per_second
        self.last = 0.0
        self.lock = asyncio.Lock()

    async def wait(self):
        async with self.lock:
            gap = self.last + self.min_gap - time.monotonic()
            if gap > 0:
                await asyncio.sleep(gap)
            self.last = time.monotonic()


class KiteProvider(MarketDataProvider):
    name = "kite"
    mode = "live"

    def __init__(self, api_key: str, access_token: str, index_symbols: set[str], client: httpx.AsyncClient | None = None,
                 poll_interval: float = 2.0):
        self.index_symbols = index_symbols
        self.client = client or httpx.AsyncClient(base_url=BASE, timeout=15)
        self.headers = {"X-Kite-Version": "3", "Authorization": f"token {api_key}:{access_token}"}
        self.tokens: dict[str, int] = {}
        self.hist_limiter = RateLimiter(3)
        self.quote_limiter = RateLimiter(1)
        self.poll_interval = poll_interval

    @classmethod
    def from_keychain(cls, index_symbols: set[str]) -> "KiteProvider":
        key, tok = get_secret("kite_api_key"), get_secret("kite_access_token")
        if not key or not tok:
            raise ProviderError("Kite credentials not found in the OS keychain (kite_api_key, kite_access_token)")
        return cls(key, tok, index_symbols)

    def _exch(self, symbol: str) -> str:
        return ("BSE" if symbol == "SENSEX" else "NSE")

    async def _get(self, path: str, params=None, limiter: RateLimiter | None = None, retries: int = 3) -> httpx.Response:
        for attempt in range(retries):
            if limiter:
                await limiter.wait()
            try:
                r = await self.client.get(path, params=params, headers=self.headers)
            except httpx.TransportError as e:
                if attempt == retries - 1:
                    raise ProviderError(f"network error: {e}") from e
                await asyncio.sleep(0.5 * 2 ** attempt)
                continue
            if r.status_code == 429:
                await asyncio.sleep(1.0 * 2 ** attempt)
                continue
            if r.status_code == 403:
                raise ProviderError("Kite rejected the session (403): access token expired or invalid — log in again")
            if r.status_code >= 400:
                raise ProviderError(f"Kite error {r.status_code}: {r.text[:200]}")
            return r
        raise ProviderError("Kite rate limit: retries exhausted")

    async def _load_instruments(self) -> None:
        if self.tokens:
            return
        for ex in ("NSE", "BSE"):
            r = await self._get(f"/instruments/{ex}")
            for row in csv.DictReader(io.StringIO(r.text)):
                key = f"{ex}:{row['tradingsymbol']}"
                self.tokens[key] = int(row["instrument_token"])

    async def candles(self, symbol: str, tf: str, bars: int = 500) -> Candles:
        await self._load_instruments()
        base_tf = {"4h": "1h", "1w": "1d", "1M": "1d"}.get(tf, tf)
        if base_tf not in INTERVAL:
            raise ProviderError(f"unsupported timeframe {tf}")
        tok = self.tokens.get(f"{self._exch(symbol)}:{symbol}")
        if tok is None:
            raise ProviderError(f"{symbol} not found in Kite instrument master")
        interval, days = INTERVAL[base_tf]
        now = datetime.now(IST)
        params = {"from": (now - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S"), "to": now.strftime("%Y-%m-%d %H:%M:%S")}
        r = await self._get(f"/instruments/historical/{tok}/{interval}", params, self.hist_limiter)
        rows = r.json()["data"]["candles"]
        if not rows:
            raise ProviderError(f"no candles for {symbol} {tf}")
        a = np.array([[datetime.fromisoformat(x[0]).timestamp(), *x[1:6]] for x in rows], dtype=float)
        c = Candles(symbol, base_tf, a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4], a[:, 5].astype(np.int64),
                    source="kite", mode=self.mode)
        if tf == "4h":
            c = resample_intraday(c, 240, "4h")  # from hourly bars; buckets anchored at 09:15
        elif tf in ("1w", "1M"):
            c = resample_calendar(c, tf)
        return c.tail(bars)

    async def quotes(self, symbols: list[str]) -> dict[str, Quote]:
        out: dict[str, Quote] = {}
        for i in range(0, len(symbols), 500):  # /quote accepts up to 500 instruments
            chunk = symbols[i:i + 500]
            r = await self._get("/quote", [("i", f"{self._exch(s)}:{s}") for s in chunk], self.quote_limiter)
            data = r.json()["data"]
            for s in chunk:
                d = data.get(f"{self._exch(s)}:{s}")
                if not d:
                    continue
                ts = d.get("last_trade_time") or d.get("timestamp")
                ex_ts = datetime.fromisoformat(ts).replace(tzinfo=IST).timestamp() if ts else None
                out[s] = Quote(s, float(d["last_price"]), float(d["ohlc"]["close"]), int(d.get("volume") or 0),
                               exchange_ts=ex_ts, mode=self.mode, source="kite")
        return out

    async def stream(self, symbols: list[str]) -> AsyncIterator[dict[str, Quote]]:
        while True:
            yield await self.quotes(symbols)
            await asyncio.sleep(self.poll_interval)
