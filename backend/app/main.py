"""FastAPI analytics service. Bind to 127.0.0.1 only; every route requires the bearer token."""
from __future__ import annotations

import asyncio
import logging
import time
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Query, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from .config import load_settings
from .db import Store
from .providers.base import TIMEFRAMES, MarketDataProvider, ProviderError
from .providers.demo import DemoProvider
from .security import require_bearer, ws_authorized
from .sessions import session_status
from .universe import NIFTY50_SNAPSHOT_AS_OF, default_universe, Instrument
from .quote_hub import QuoteHub
from . import alerts as alerts_mod

logging.basicConfig(level=logging.INFO, format='{"ts":"%(asctime)s","level":"%(levelname)s","logger":"%(name)s","msg":"%(message)s"}')
log = logging.getLogger("mit")

settings = load_settings()


INDEX_SYMBOLS = {i.symbol for i in default_universe() if i.kind == "index"}


def chosen_provider_id(store: Store) -> str:
    """Explicit env var wins (dev/tests), then the user's choice saved in settings, then Yahoo."""
    return settings.provider or store.get_setting("provider") or "yahoo"


def build_provider(pid: str) -> MarketDataProvider:
    from .providers.registry import build
    return build(pid, INDEX_SYMBOLS)


def activate(provider: MarketDataProvider) -> None:
    S.provider = provider
    S.universe = default_universe(include_demo_fictional=provider.mode == "demo", nifty50=getattr(S, "constituents_override", None))
    known = {i.symbol for i in S.universe}
    for c in (S.store.get_setting("custom_instruments") or []) if hasattr(S, "store") else []:
        if c["symbol"] not in known:  # stocks the user added beyond the Nifty 50
            S.universe.append(Instrument(c["symbol"], c.get("name") or c["symbol"], c.get("sector") or "Other", "equity", "NSE"))


class State:
    store: Store
    provider: MarketDataProvider
    universe: list[Instrument]
    last_update: float = 0.0
    provider_error: str | None = None


S = State()
HUB = QuoteHub(lambda: S.provider)
ALERTS: alerts_mod.Alerts | None = None
_fallback = None  # Yahoo chart fallback when a broker refuses historical data
BACKGROUND: list = []  # coroutine factories registered by route modules; started with the server


@asynccontextmanager
async def lifespan(app: FastAPI):
    global ALERTS
    S.store = Store(settings.db_path)
    ALERTS = alerts_mod.Alerts(S.store)
    HUB.listeners.append(lambda batch: ALERTS.check_quotes(batch))
    if HUB.notify_all not in alerts_mod.SINKS:
        alerts_mod.SINKS.append(HUB.notify_all)
    S.constituents_override = S.store.get_setting("nifty50_constituents")
    try:
        activate(build_provider(chosen_provider_id(S.store)))
    except ProviderError as e:  # fall back honestly, and say so
        log.error("provider init failed: %s; falling back to DEMO", e)
        S.provider_error = str(e)
        activate(DemoProvider(index_symbols=INDEX_SYMBOLS))
    if not S.store.watchlists():
        S.store.save_watchlist("Nifty 50", [i.symbol for i in S.universe if i.kind == "equity" and i.exchange != "DEMO"])
        S.store.save_watchlist("Indices", [i.symbol for i in S.universe if i.kind == "index"], kind="index")
    if settings.token_was_generated:
        log.warning("MIT_API_TOKEN not set; generated a one-off token for this run: %s", settings.api_token)
    tasks = [asyncio.create_task(factory()) for factory in [HUB.run, *BACKGROUND]]
    yield
    for t in tasks:
        t.cancel()


app = FastAPI(title="Market Intelligence Terminal — analytics", version="0.1.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.allowed_origins,
                   allow_origin_regex=r"^http://(localhost|127\.0\.0\.1):\d+$", allow_methods=["*"],
                   allow_headers=["authorization", "content-type"])
auth = Depends(require_bearer(settings.api_token))


def instrument(symbol: str) -> Instrument:
    for i in S.universe:
        if i.symbol == symbol:
            return i
    raise HTTPException(404, f"unknown symbol {symbol}")


async def get_candles(symbol: str, tf: str, bars: int = 500):
    if tf not in TIMEFRAMES:
        raise HTTPException(400, f"tf must be one of {TIMEFRAMES}")
    try:
        c = await S.provider.candles(symbol, tf, bars)
        if S.provider.mode != "demo":
            S.store.upsert_candles(S.provider.name, c)
        return c
    except ProviderError as e:
        # Broker refused (e.g. historical-data rate limit): fall back to Yahoo charts, labelled as such,
        # then to the local cache — never to invented data.
        if S.provider.name not in ("yahoo", "demo"):
            try:
                global _fallback
                if _fallback is None:
                    from .providers.yahoo import YahooProvider
                    _fallback = YahooProvider()
                c = await _fallback.candles(symbol, tf, bars)
                c.source = f"yahoo (fallback: {S.provider.name} refused)"
                log.warning("charts for %s %s from Yahoo fallback: %s", symbol, tf, e)
                return c
            except ProviderError as e2:
                log.warning("Yahoo fallback also failed for %s %s: %s", symbol, tf, e2)
        cached = S.store.load_candles(S.provider.name, symbol, tf, bars)
        if cached is None:
            raise HTTPException(503, f"provider unavailable and no cache: {e}")
        log.warning("serving cached candles for %s %s: %s", symbol, tf, e)
        return cached


# ---------------- core routes ----------------
@app.get("/api/status", dependencies=[auth])
async def status():
    return {
        "provider": S.provider.describe(),
        "provider_error": S.provider_error,
        "session": session_status(),
        "last_update": S.last_update,
        "server_time": time.time(),
        "universe_as_of": "imported official constituent file" if getattr(S, "constituents_override", None) else NIFTY50_SNAPSHOT_AS_OF,
        "disclaimer": ("DEMO MODE: all prices are synthetic and do not represent real securities."
                       if S.provider.mode == "demo" else
                       f"{S.provider.mode.upper()} data from {S.provider.name}"),
    }


@app.get("/api/universe", dependencies=[auth])
async def universe():
    return [i.to_dict() for i in S.universe]


@app.get("/api/search", dependencies=[auth])
async def search(q: str = Query(min_length=1), all_nse: bool = False):
    ql = q.lower()
    hits = [i for i in S.universe if ql in i.symbol.lower() or ql in i.name.lower()]
    hits.sort(key=lambda i: (not i.symbol.lower().startswith(ql), i.symbol))
    out = [i.to_dict() for i in hits[:20]]
    if all_nse and hasattr(S.provider, "search") and len(q.strip()) >= 2:
        known = {i.symbol for i in S.universe}
        try:
            for sym in await S.provider.search(q):
                if sym not in known:
                    out.append({"symbol": sym, "name": sym, "sector": "", "kind": "equity", "exchange": "NSE", "not_in_universe": True})
        except ProviderError:
            pass
    return out[:30]


class CustomIn(BaseModel):
    symbol: str


@app.post("/api/universe/custom", dependencies=[auth])
async def add_custom_instrument(c: CustomIn):
    """Add any NSE stock to the app (ticker, watchlists, popup). Checked against the live provider first."""
    sym = c.symbol.strip().upper()
    if not sym or len(sym) > 20:
        raise HTTPException(400, "invalid symbol")
    if any(i.symbol == sym for i in S.universe):
        return {"ok": True, "symbol": sym, "already": True}
    try:
        q = await S.provider.quotes([sym])
    except ProviderError as e:
        raise HTTPException(400, f"Could not get a price for {sym}: {e}")
    if sym not in q:
        raise HTTPException(404, f"{sym} not found on NSE via {S.provider.name}")
    lst = [x for x in (S.store.get_setting("custom_instruments") or []) if x["symbol"] != sym]
    lst.append({"symbol": sym, "name": sym, "sector": "Other"})
    S.store.set_setting("custom_instruments", lst)
    S.universe.append(Instrument(sym, sym, "Other", "equity", "NSE"))
    return {"ok": True, "symbol": sym}


@app.get("/api/quotes", dependencies=[auth])
async def quotes(symbols: str):
    syms = [s for s in symbols.split(",") if s]
    qs = await S.provider.quotes(syms)
    now, open_ = time.time(), session_status()["is_open"]
    return {s: q.to_json(now, open_) for s, q in qs.items()}


@app.get("/api/candles/{symbol}", dependencies=[auth])
async def candles(symbol: str, tf: str = "1d", bars: int = Query(500, le=5000)):
    instrument(symbol)
    return (await get_candles(symbol, tf, bars)).to_json()


class WatchlistIn(BaseModel):
    name: str
    symbols: list[str]
    kind: str = "custom"


@app.get("/api/watchlists", dependencies=[auth])
async def watchlists():
    return S.store.watchlists()


@app.put("/api/watchlists", dependencies=[auth])
async def save_watchlist(w: WatchlistIn):
    known = {i.symbol for i in S.universe}
    bad = [s for s in w.symbols if s not in known]
    if bad:
        raise HTTPException(400, f"unknown symbols: {bad}")
    return S.store.save_watchlist(w.name, w.symbols, w.kind)


@app.delete("/api/watchlists/{wid}", dependencies=[auth])
async def delete_watchlist(wid: int):
    S.store.delete_watchlist(wid)
    return {"ok": True}


@app.websocket("/ws/quotes")
async def ws_quotes(ws: WebSocket):
    if not ws_authorized(ws, settings.api_token):
        await ws.close(code=4401)
        return
    await ws.accept(subprotocol="mit.v1" if "mit.v1" in ws.headers.get("sec-websocket-protocol", "") else None)
    symbols = [s for s in ws.query_params.get("symbols", "").split(",") if s]
    cid, q = HUB.subscribe(symbols)

    async def send(kind: str, payload) -> None:
        if kind == "quotes":
            now, open_ = time.time(), session_status()["is_open"]
            S.last_update = now
            await ws.send_json({"type": "quotes", "provider": S.provider.name, "feed": HUB.mode,
                                "data": {s: v.to_json(now, open_) for s, v in payload.items()}})
        elif kind == "alert":
            await ws.send_json({"type": "alert", "alert": payload})
        else:
            await ws.send_json({"type": "error", "message": payload})
    try:
        snap = HUB.snapshot(symbols)
        if snap:
            await send("quotes", snap)
        while True:
            kind, payload = await q.get()
            if kind == "quotes":  # coalesce a burst of ticks: at most 5 screen updates per second
                merged = dict(payload)
                await asyncio.sleep(0.2)
                while not q.empty():
                    k2, p2 = q.get_nowait()
                    if k2 == "quotes":
                        merged.update(p2)
                await send("quotes", merged)
            else:
                await send(kind, payload)
    except (WebSocketDisconnect, asyncio.CancelledError, RuntimeError):
        pass
    finally:
        HUB.unsubscribe(cid)


from . import routes_analytics, routes_provider  # noqa: E402,F401  (registers routes)
