"""Yahoo Finance public chart API — UNOFFICIAL, no credentials.

Honest labelling: Yahoo publishes no official API or SLA for this endpoint; it can lag, change or
rate-limit without notice, and its terms restrict automated/commercial use. Treat it as a
personal-use stopgap until a broker API (Angel One / Kite) is configured. Every quote carries the
exchange's last-trade time from Yahoo, so the UI shows exactly how fresh it is.
"""
from __future__ import annotations

import asyncio
import time
from typing import AsyncIterator
from urllib.parse import quote as urlquote

import httpx
import numpy as np

from ..analytics.resample import resample_intraday
from .base import Candles, MarketDataProvider, ProviderError, Quote

BASE = "https://query1.finance.yahoo.com"
UA = {"User-Agent": "Mozilla/5.0 (Macintosh) MarketTerminal/0.1", "Accept": "application/json"}

INDEX_MAP = {
    "NIFTY 50": "^NSEI", "NIFTY BANK": "^NSEBANK", "SENSEX": "^BSESN", "NIFTY FIN SERVICE": "NIFTY_FIN_SERVICE.NS",
    "NIFTY IT": "^CNXIT", "NIFTY AUTO": "^CNXAUTO", "NIFTY PHARMA": "^CNXPHARMA", "NIFTY FMCG": "^CNXFMCG",
    "NIFTY METAL": "^CNXMETAL", "NIFTY REALTY": "^CNXREALTY", "NIFTY ENERGY": "^CNXENERGY",
    "NIFTY MIDCAP 100": "NIFTY_MIDCAP_100.NS", "NIFTY SMLCAP 100": "^CNXSC", "INDIA VIX": "^INDIAVIX",
}
# tf → (yahoo interval, range)
INTERVALS = {"1m": ("1m", "7d"), "5m": ("5m", "60d"), "15m": ("15m", "60d"), "1h": ("60m", "730d"),
             "4h": ("60m", "730d"), "1d": ("1d", "5y"), "1w": ("1wk", "10y"), "1M": ("1mo", "max")}
TTL = {"1m": 30, "5m": 60, "15m": 90, "1h": 180, "4h": 180, "1d": 600, "1w": 1800, "1M": 3600}


def ysym(symbol: str) -> str:
    return INDEX_MAP.get(symbol, f"{symbol}.NS")


class YahooProvider(MarketDataProvider):
    name = "yahoo"
    mode = "delayed"
    label = "Yahoo Finance (unofficial, no key)"
    poll_interval = 15.0

    def __init__(self, client: httpx.AsyncClient | None = None):
        self.client = client or httpx.AsyncClient(base_url=BASE, timeout=15, headers=UA, follow_redirects=True)
        self.sem = asyncio.Semaphore(4)
        self._candles: dict[tuple[str, str], tuple[float, Candles]] = {}
        self._quotes: dict[str, tuple[float, Quote]] = {}

    async def _get(self, path: str, params: dict, retries: int = 3) -> dict:
        async with self.sem:
            for attempt in range(retries):
                try:
                    r = await self.client.get(path, params=params)
                except httpx.TransportError as e:
                    if attempt == retries - 1:
                        raise ProviderError(f"Yahoo unreachable: {e}") from e
                    await asyncio.sleep(0.5 * 2 ** attempt)
                    continue
                if r.status_code == 429:
                    await asyncio.sleep(1.5 * 2 ** attempt)
                    continue
                if r.status_code >= 400:
                    raise ProviderError(f"Yahoo error {r.status_code}")
                return r.json()
        raise ProviderError("Yahoo rate limit (429): retries exhausted")

    async def candles(self, symbol: str, tf: str, bars: int = 500) -> Candles:
        if tf not in INTERVALS:
            raise ProviderError(f"unsupported timeframe {tf}")
        hit = self._candles.get((symbol, tf))
        if hit and time.time() - hit[0] < TTL[tf]:
            return hit[1].tail(bars)
        interval, rng = INTERVALS[tf]
        d = await self._get(f"/v8/finance/chart/{urlquote(ysym(symbol), safe='')}", {"interval": interval, "range": rng})
        res = (d.get("chart") or {}).get("result")
        if not res:
            raise ProviderError(f"no Yahoo data for {symbol}: {(d.get('chart') or {}).get('error')}")
        r = res[0]
        ts = r.get("timestamp") or []
        q = r["indicators"]["quote"][0]
        rows = [(t, o, h, l, c, v or 0) for t, o, h, l, c, v in zip(ts, q["open"], q["high"], q["low"], q["close"], q["volume"])
                if None not in (o, h, l, c)]
        if not rows:
            raise ProviderError(f"empty Yahoo series for {symbol} {tf}")
        a = np.array(rows, dtype=float)
        c = Candles(symbol, "1h" if tf == "4h" else tf, a[:, 0].astype(np.int64), a[:, 1], a[:, 2], a[:, 3], a[:, 4],
                    a[:, 5].astype(np.int64), source="yahoo (unofficial)", mode=self.mode, adjusted=True)
        if tf == "4h":
            c = resample_intraday(c, 240, "4h")
        self._candles[(symbol, tf)] = (time.time(), c)
        return c.tail(bars)

    async def quotes(self, symbols: list[str]) -> dict[str, Quote]:
        now = time.time()
        need = [s for s in symbols if not (s in self._quotes and now - self._quotes[s][0] < 10)]
        for i in range(0, len(need), 20):  # spark accepts ~20 symbols per call
            chunk = need[i:i + 20]
            back = {ysym(s): s for s in chunk}
            d = await self._get("/v7/finance/spark", {"symbols": ",".join(back), "range": "1d", "interval": "5m"})
            for item in (d.get("spark") or {}).get("result") or []:
                s = back.get(item.get("symbol"))
                resp = (item.get("response") or [None])[0]
                if not s or not resp:
                    continue
                m = resp.get("meta", {})
                ltp, prev = m.get("regularMarketPrice"), m.get("chartPreviousClose") or m.get("previousClose")
                if ltp is None or prev is None:
                    continue
                vol = m.get("regularMarketVolume")
                if vol is None:
                    vols = (resp.get("indicators", {}).get("quote") or [{}])[0].get("volume") or []
                    vol = int(sum(v for v in vols if v))
                self._quotes[s] = (now, Quote(s, float(ltp), float(prev), int(vol or 0), exchange_ts=m.get("regularMarketTime"),
                                              received_ts=now, mode=self.mode, source="yahoo (unofficial)"))
        return {s: self._quotes[s][1] for s in symbols if s in self._quotes}

    async def stream(self, symbols: list[str]) -> AsyncIterator[dict[str, Quote]]:
        while True:
            yield await self.quotes(symbols)
            await asyncio.sleep(self.poll_interval)
