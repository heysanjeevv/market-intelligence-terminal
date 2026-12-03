"""Market-data provider contract. Every provider must label its data honestly."""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field, asdict
from typing import AsyncIterator

import numpy as np

TIMEFRAMES = ["1m", "5m", "15m", "1h", "4h", "1d", "1w", "1M"]
INTRADAY = {"1m": 1, "5m": 5, "15m": 15, "1h": 60, "4h": 240}


@dataclass
class Candles:
    symbol: str
    tf: str
    t: np.ndarray  # epoch seconds (UTC) of bar open
    o: np.ndarray
    h: np.ndarray
    l: np.ndarray
    c: np.ndarray
    v: np.ndarray
    source: str
    mode: str  # "live" | "delayed" | "demo" | "cache"
    adjusted: bool = True

    def __len__(self) -> int:
        return len(self.t)

    def tail(self, n: int) -> "Candles":
        s = slice(-n, None) if n < len(self) else slice(None)
        return Candles(self.symbol, self.tf, self.t[s], self.o[s], self.h[s], self.l[s], self.c[s], self.v[s],
                       self.source, self.mode, self.adjusted)

    def head(self, n: int) -> "Candles":
        s = slice(0, n)
        return Candles(self.symbol, self.tf, self.t[s], self.o[s], self.h[s], self.l[s], self.c[s], self.v[s],
                       self.source, self.mode, self.adjusted)

    def to_json(self) -> dict:
        return {
            "symbol": self.symbol, "tf": self.tf, "source": self.source, "mode": self.mode,
            "adjusted": self.adjusted,
            "bars": [
                {"time": int(t), "open": round(float(o), 2), "high": round(float(h), 2),
                 "low": round(float(l), 2), "close": round(float(c), 2), "volume": int(v)}
                for t, o, h, l, c, v in zip(self.t, self.o, self.h, self.l, self.c, self.v)
            ],
        }


@dataclass
class Quote:
    symbol: str
    ltp: float
    prev_close: float
    volume: int
    exchange_ts: float | None  # epoch seconds from exchange, None if provider gives none
    received_ts: float = field(default_factory=time.time)
    mode: str = "demo"  # "live" | "delayed" | "demo"
    delay_seconds: int = 0
    source: str = ""

    @property
    def change(self) -> float:
        return self.ltp - self.prev_close

    @property
    def change_pct(self) -> float:
        return (self.change / self.prev_close * 100.0) if self.prev_close else 0.0

    def freshness(self, now: float, market_open: bool, stale_after: float = 60.0) -> str:
        if self.mode == "demo":
            return "demo"
        ref = self.exchange_ts or self.received_ts
        if market_open and now - ref > stale_after + self.delay_seconds:
            return "stale"
        return self.mode

    def to_json(self, now: float | None = None, market_open: bool = False) -> dict:
        d = asdict(self)
        d.update(change=round(self.change, 2), change_pct=round(self.change_pct, 2),
                 ltp=round(self.ltp, 2), prev_close=round(self.prev_close, 2),
                 status=self.freshness(now or time.time(), market_open))
        return d


class ProviderError(RuntimeError):
    pass


class MarketDataProvider(ABC):
    name: str = "abstract"
    mode: str = "demo"  # what the user is entitled to: live | delayed | demo
    delay_seconds: int = 0

    @abstractmethod
    async def candles(self, symbol: str, tf: str, bars: int = 500) -> Candles: ...

    @abstractmethod
    async def quotes(self, symbols: list[str]) -> dict[str, Quote]: ...

    @abstractmethod
    def stream(self, symbols: list[str]) -> AsyncIterator[dict[str, Quote]]: ...

    def describe(self) -> dict:
        return {"name": self.name, "mode": self.mode, "delay_seconds": self.delay_seconds}
