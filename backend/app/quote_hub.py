"""One shared quote feed for every open window.

Before: each WebSocket client polled the provider on its own (ticker + popup = double load, 2 s).
Now: a single loop watches the union of all subscribed symbols and fans updates out to each client.
  • providers with `ticks()` (Angel One SmartAPI WebSocket) stream tick-by-tick;
  • otherwise the hub polls at the provider's `fast_interval` (Angel 1 s, Kite 2 s, Yahoo 10 s, Demo 1 s).
If streaming fails, the hub falls back to polling for a minute and then retries streaming.
"""
from __future__ import annotations

import asyncio
import itertools
import logging
import time
from typing import Callable

from .providers.base import ProviderError, Quote

log = logging.getLogger("mit.hub")
POLL = {"angel": 2.0, "kite": 2.0, "yahoo": 10.0, "demo": 0.25}  # angel polling stays under its ~5000 quote calls/hour


class QuoteHub:
    def __init__(self, get_provider: Callable):
        self.get_provider = get_provider
        self.clients: dict[int, tuple[set[str], asyncio.Queue]] = {}
        self.latest: dict[str, Quote] = {}
        self._ids = itertools.count(1)
        self._wake = asyncio.Event()
        self.mode = "idle"            # idle | stream | poll
        self.last_tick = 0.0
        self.tick_times: list[float] = []  # recent publish times, for the diagnostics rate
        self.sym_ticks: dict[str, list[float]] = {}  # per-symbol recent tick times (diagnostics)
        self.sym_changes: dict[str, list[float]] = {}  # per-symbol times the price actually changed
        self._stream_off_until: dict[str, float] = {}
        self.listeners: list = []  # called with every published batch (e.g. price alerts)

    # ---- clients ----
    def subscribe(self, symbols: list[str]) -> tuple[int, asyncio.Queue]:
        cid = next(self._ids)
        q: asyncio.Queue = asyncio.Queue(maxsize=200)
        self.clients[cid] = (set(symbols), q)
        self._wake.set()
        return cid, q

    def unsubscribe(self, cid: int) -> None:
        self.clients.pop(cid, None)

    def symbols(self) -> set[str]:
        out: set[str] = set()
        for subs, _ in self.clients.values():
            out |= subs
        return out

    def snapshot(self, symbols) -> dict[str, Quote]:
        return {s: self.latest[s] for s in symbols if s in self.latest}

    def publish(self, batch: dict[str, Quote]) -> None:
        if not batch:
            return
        now = time.time()
        for sym, qv in batch.items():
            lst = self.sym_ticks.setdefault(sym, [])
            lst.append(now)
            if len(lst) > 200:
                del lst[:100]
            old = self.latest.get(sym)
            if old is None or old.ltp != qv.ltp:
                ch = self.sym_changes.setdefault(sym, [])
                ch.append(now)
                if len(ch) > 200:
                    del ch[:100]
        self.latest.update(batch)
        self.last_tick = now
        for fn in self.listeners:
            try:
                fn(batch)
            except Exception as e:
                log.warning("quote listener failed: %s", e)
        self.tick_times.append(self.last_tick)
        if len(self.tick_times) > 500:
            del self.tick_times[:250]
        for subs, q in list(self.clients.values()):
            part = {s: v for s, v in batch.items() if s in subs}
            if part:
                if q.full():
                    try:
                        q.get_nowait()  # drop the oldest; the newest prices matter
                    except asyncio.QueueEmpty:
                        pass
                q.put_nowait(("quotes", part))

    def notify_all(self, event: dict) -> None:
        """Push an alert to every connected window."""
        for _, q in list(self.clients.values()):
            if not q.full():
                q.put_nowait(("alert", event))

    def error(self, message: str) -> None:
        for _, q in list(self.clients.values()):
            if not q.full():
                q.put_nowait(("error", message))

    # ---- feed loop ----
    async def run(self) -> None:
        while True:
            try:
                await self._cycle()
            except asyncio.CancelledError:
                raise
            except Exception as e:  # never let the feed die
                log.warning("quote hub cycle failed: %s", e)
                await asyncio.sleep(1.0)

    async def _stream(self, prov, syms: set[str]) -> None:
        """Publish ticks until the provider changes or a client asks for new symbols.

        Waits on the next tick *or* a subscribe wake-up, so new symbols are picked up (and seeded with a
        price) immediately — even when the market is closed and no ticks arrive.
        """
        gen = prov.ticks(sorted(syms))
        it = gen.__aiter__()
        self._wake.clear()
        nxt = asyncio.ensure_future(it.__anext__())
        try:
            while True:
                wake = asyncio.ensure_future(self._wake.wait())
                done, _ = await asyncio.wait({nxt, wake}, timeout=5.0, return_when=asyncio.FIRST_COMPLETED)
                if wake not in done:
                    wake.cancel()
                else:
                    self._wake.clear()
                if nxt in done:
                    try:
                        batch = nxt.result()
                    except StopAsyncIteration:
                        return
                    self.publish(batch)
                    nxt = asyncio.ensure_future(it.__anext__())
                if self.get_provider() is not prov or not self.symbols() <= syms:
                    return  # provider switched or new symbols → resubscribe (and re-seed)
        finally:
            if not nxt.done():
                nxt.cancel()
                try:
                    await nxt
                except (asyncio.CancelledError, StopAsyncIteration, Exception):
                    pass
            try:
                await gen.aclose()
            except Exception:
                pass

    async def _cycle(self) -> None:
        prov = self.get_provider()
        syms = self.symbols()
        if not syms:
            self.mode = "idle"
            self._wake.clear()
            try:
                await asyncio.wait_for(self._wake.wait(), timeout=1.0)
            except asyncio.TimeoutError:
                pass
            return
        if hasattr(prov, "ticks") and time.time() >= self._stream_off_until.get(prov.name, 0):
            # seed prices (and previous closes) before ticks arrive
            try:
                self.publish(await prov.quotes(sorted(syms)))
            except ProviderError as e:
                self.error(str(e))
            try:
                self.mode = "stream"
                await self._stream(prov, syms)
                return
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("%s streaming unavailable (%s); polling for 60 s", prov.name, e)
                self._stream_off_until[prov.name] = time.time() + 60
        self.mode = "poll"
        try:
            if hasattr(prov, "tick"):
                prov.tick(sorted(syms))  # demo random walk
            self.publish(await prov.quotes(sorted(syms)))
        except ProviderError as e:
            self.error(str(e))
        await asyncio.sleep(POLL.get(prov.name, 2.0))
