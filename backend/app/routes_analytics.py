"""Analytics routes: SMC, multi-timeframe, scanner, breadth, index contribution."""
from __future__ import annotations

import asyncio
import os
import re
import time

from fastapi import HTTPException, Query

from .analytics.breadth import breadth, contribution
from .analytics.mtf import combine, timeframe_view
from .analytics.scanner import CONDITIONS, scan_symbol
from .analytics.smc import analyze
from .main import S, app, auth, get_candles, instrument, log
from .universe import SECTOR_INDEX_MAP

_cache: dict[str, tuple[float, object]] = {}


async def cached(key: str, ttl: float, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = await fn()
    _cache[key] = (time.time(), val)
    return val


def equities() -> list:
    return [i for i in S.universe if i.kind == "equity"]


def constituents(index_symbol: str) -> list[str]:
    if index_symbol in ("NIFTY 50", "SENSEX"):
        # SENSEX is a 30-stock BSE index; its list is not bundled, so Nifty 50 names are NOT used for it.
        return [i.symbol for i in equities() if i.exchange == "NSE"] if index_symbol == "NIFTY 50" else []
    sectors = SECTOR_INDEX_MAP.get(index_symbol)
    if not sectors:
        return []
    return [i.symbol for i in equities() if i.sector in sectors and i.exchange == "NSE"]


@app.get("/api/smc/{symbol}", dependencies=[auth])
async def smc(symbol: str, tf: str = "1d", bars: int = Query(600, le=3000)):
    instrument(symbol)
    c = await get_candles(symbol, tf, bars)
    out = await asyncio.to_thread(analyze, c)
    daily = await get_candles(symbol, "1d", 260)
    w = daily.tail(250)
    out["range52"] = {"high": float(w.h.max()), "low": float(w.l.min()), "sessions": len(w)}
    return out


async def mtf_for(symbol: str) -> dict:
    async def run():
        views = []
        for tf in ("15m", "1h", "1d", "1w"):
            c = await get_candles(symbol, tf, 400)
            views.append(await asyncio.to_thread(timeframe_view, c))
        return {"symbol": symbol, "timeframes": views, "combined": combine(views)}
    return await cached(f"mtf:{symbol}", 60, run)


@app.get("/api/mtf/{symbol}", dependencies=[auth])
async def mtf(symbol: str):
    instrument(symbol)
    return await mtf_for(symbol)


@app.get("/api/scanner", dependencies=[auth])
async def scanner(tf: str = "1d", sector: str | None = None, watchlist: str | None = None,
                  min_volume: int = 0, min_score: int = 0, with_mtf: bool = True, min_market_cap: float | None = None):
    syms = [i for i in equities()]
    if sector:
        syms = [i for i in syms if i.sector == sector]
    if watchlist:
        wl = next((w for w in S.store.watchlists() if w["name"] == watchlist), None)
        if wl is None:
            raise HTTPException(404, "unknown watchlist")
        syms = [i for i in syms if i.symbol in wl["symbols"]]
    notes = []
    if min_market_cap is not None:
        notes.append("Market-cap filter ignored: market capitalisation requires licensed fundamentals data.")

    async def run():
        bench = await get_candles("NIFTY 50", tf, 300)
        out = []
        for i in syms:
            c = await get_candles(i.symbol, tf, 300)
            m = await mtf_for(i.symbol) if with_mtf else None
            r = await asyncio.to_thread(scan_symbol, c, bench, m, None)
            r["sector"], r["name"] = i.sector, i.name
            out.append(r)
        return out

    rows = await cached(f"scan:{tf}:{with_mtf}:{','.join(i.symbol for i in syms)}", 60, run)
    rows = [r for r in rows if r.get("score") is not None and r["score"] >= min_score and r["volume"] >= min_volume]
    rows.sort(key=lambda r: (-r["score"], r["symbol"]))
    return {"tf": tf, "weights": CONDITIONS, "results": rows, "notes": notes,
            "disclaimer": "Scores measure how many transparent conditions matched. They are not forecasts or recommendations."}


@app.get("/api/breadth", dependencies=[auth])
async def market_breadth(universe: str = "NIFTY 50"):
    syms = constituents(universe)
    if not syms:
        raise HTTPException(404, f"no constituent list available for {universe}")
    qs = await S.provider.quotes(syms)

    async def daily():
        return {s: await get_candles(s, "1d", 260) for s in syms}
    d = await cached(f"daily:{universe}", 300, daily)
    return {"universe": universe, **breadth(qs, d)}


@app.get("/api/index/{symbol}", dependencies=[auth])
async def index_view(symbol: str):
    inst = instrument(symbol)
    if inst.kind != "index":
        raise HTTPException(400, "not an index")
    syms = constituents(symbol)
    if not syms:
        return {"index": symbol, "available": False,
                "reason": "No verified constituent list bundled for this index. Import the official NSE/BSE constituent file."}
    qs = await S.provider.quotes(syms + [symbol])
    iq = qs.pop(symbol)
    contrib = contribution(iq, qs, weights=None)
    sectors: dict[str, int] = {}
    for s in syms:
        sec = instrument(s).sector
        sectors[sec] = sectors.get(sec, 0) + 1
    return {"index": symbol, "available": True, "constituent_count": len(syms), "contribution": contrib,
            "sector_counts": sectors,
            "sector_weights_note": "Sector weights by constituent count. Free-float weights require a licence from NSE Indices.",
            "constituents": [{"symbol": s, "ltp": round(q.ltp, 2), "change_pct": round(q.change_pct, 2)} for s, q in qs.items()]}


# ---------------------------------------------------------------- fundamentals / news / summary
import json  # noqa: E402
from pathlib import Path  # noqa: E402

from pydantic import BaseModel  # noqa: E402

from .config import load_news_feeds  # noqa: E402
from .main import settings as _settings  # noqa: E402
from .fundamentals import service as fservice  # noqa: E402
from .news import engine as news_engine  # noqa: E402
from . import summary as summary_mod  # noqa: E402

_DEMO_FUND = Path(__file__).parent / "data" / "demo_fundamentals.json"


def _ensure_demo_fundamentals():
    if S.provider.mode == "demo" and S.store.load_fundamentals("DEMOCO") is None and _DEMO_FUND.exists():
        S.store.save_fundamentals("DEMOCO", json.loads(_DEMO_FUND.read_text()), "fictional demo fixture")


_yahoo_fund = None
_fund_locks: dict[str, asyncio.Lock] = {}
AUTO_TTL = 24 * 3600


def _age_seconds(iso: str) -> float:
    from datetime import datetime, timezone
    try:
        return (datetime.now(timezone.utc) - datetime.fromisoformat(iso)).total_seconds()
    except ValueError:
        return float("inf")


async def load_or_fetch_fundamentals(symbol: str):
    """Imported (licensed) data always wins. Otherwise auto-fetch from Yahoo (unofficial), cached 24 h."""
    global _yahoo_fund
    inst = instrument(symbol)
    rec = S.store.load_fundamentals(symbol)
    if inst.kind != "equity" or inst.exchange != "NSE" or os.environ.get("MIT_AUTO_FUNDAMENTALS", "1") == "0":
        return rec
    if rec and (not rec[0].get("auto_source") or _age_seconds(rec[1]) < AUTO_TTL):
        return rec
    async with _fund_locks.setdefault(symbol, asyncio.Lock()):
        rec = S.store.load_fundamentals(symbol)  # another request may have just fetched it
        if rec and (not rec[0].get("auto_source") or _age_seconds(rec[1]) < AUTO_TTL):
            return rec
        if _yahoo_fund is None:
            from .fundamentals.yahoo_fund import YahooFundamentals
            _yahoo_fund = YahooFundamentals()
        peers = [i.symbol for i in equities() if i.sector == inst.sector and i.symbol != symbol and i.exchange == "NSE"][:8]
        try:
            payload = await asyncio.to_thread(_yahoo_fund.build, symbol, inst.name, inst.sector, peers)
        except Exception as e:  # network/format problems: keep any older copy rather than failing
            log.warning("auto fundamentals for %s failed: %s", symbol, e)
            return rec
        if payload and not fservice.validate(payload):
            S.store.save_fundamentals(symbol, payload, "auto: yahoo (unofficial)")
            return S.store.load_fundamentals(symbol)
        return rec


def roll_valuation_forward(payload: dict, daily) -> dict:
    """Auto-fetched P/E and P/B are dated (Yahoo updates them ~weekly). Earnings and book value don't change
    between reports, so scale both by the price move since that date. Only with real prices, never DEMO."""
    v = payload.get("valuation") or {}
    if not (payload.get("auto_source") or payload.get("roll_valuation")) or daily is None or daily.mode == "demo" or not v.get("as_of") or len(daily) < 2:
        return payload
    from datetime import date, datetime
    try:
        ts0 = datetime.fromisoformat(v["as_of"]).timestamp()
    except ValueError:
        return payload
    idx = [i for i, t in enumerate(daily.t) if t <= ts0 + 86400]
    if not idx:
        return payload
    then, now = float(daily.c[idx[-1]]), float(daily.c[-1])
    if then <= 0:
        return payload
    k = now / then
    v2 = dict(v, as_of=date.today().isoformat(), rolled_from=v["as_of"], price_change_factor=round(k, 4))
    for key in ("pe", "pb"):
        if v.get(key):
            v2[key] = v[key] * k
    if v.get("dividend_yield_pct"):
        v2["dividend_yield_pct"] = v["dividend_yield_pct"] / k
    return {**payload, "valuation": v2}


async def fundamentals_report(symbol: str, weights: dict | None = None) -> dict:
    _ensure_demo_fundamentals()
    rec = await load_or_fetch_fundamentals(symbol)
    official = S.store.get_setting(f"official:{symbol}")
    if rec is None and not official:
        return {"available": False, "reason": f"No fundamentals found for {symbol} (none imported, and the free source returned nothing).",
                "score": {"score": None, "reason": "no data", "components": []}, "red_flags": [], "strategies": []}
    payload, imported_at = rec if rec else (None, "")
    if official:
        from .fundamentals.official import apply as apply_official
        from .fundamentals.yahoo_fund import sector_type as _stype
        inst = instrument(symbol)
        payload = apply_official(payload, official, symbol, inst.name, inst.sector, _stype(symbol))
        imported_at = max([imported_at] + [f["imported_at"] for f in official.get("filings", [])])
    daily = await get_candles(symbol, "1d", 300)
    payload = roll_valuation_forward(payload, daily)
    bench = await get_candles("NIFTY 50", "1d", 300)
    rep = await asyncio.to_thread(fservice.build, payload, imported_at, daily, bench, weights)
    if rep["score"]["score"] is not None:
        S.store.save_score(symbol, imported_at[:10], rep["score"]["score"], rep["score"]["confidence"],
                           {c["name"]: c["points"] for c in rep["score"]["components"]})
    rep["stored_score_history"] = S.store.score_history(symbol)
    return rep


@app.get("/api/fundamentals/{symbol}", dependencies=[auth])
async def fundamentals(symbol: str):
    instrument(symbol)
    w = S.store.get_setting("score_weights")
    return await fundamentals_report(symbol, w)


@app.post("/api/fundamentals/import", dependencies=[auth])
async def import_fundamentals(payload: dict):
    errs = fservice.validate(payload)
    if errs:
        raise HTTPException(422, {"errors": errs})
    instrument(payload["symbol"])
    S.store.save_fundamentals(payload["symbol"], payload, "user import")
    return {"ok": True, "symbol": payload["symbol"], "periods": len(payload["annual"])}


class Weights(BaseModel):
    business_quality: float = 20
    financial_strength: float = 20
    growth_consistency: float = 15
    cash_flow_quality: float = 15
    valuation: float = 15
    risk_governance: float = 15


@app.get("/api/settings/score-weights", dependencies=[auth])
async def get_weights():
    return S.store.get_setting("score_weights") or Weights().model_dump()


@app.put("/api/settings/score-weights", dependencies=[auth])
async def put_weights(w: Weights):
    if any(v < 0 for v in w.model_dump().values()) or sum(w.model_dump().values()) <= 0:
        raise HTTPException(400, "weights must be non-negative and not all zero")
    S.store.set_setting("score_weights", w.model_dump())
    return w


from .main import BACKGROUND  # noqa: E402

_news_src = None
NEWS_DAYS = 14


def _news_sources():
    global _news_src
    if _news_src is None:
        from .news.sources import NewsSources
        _news_src = NewsSources()
    return _news_src


def poll_nse_announcements() -> int:
    """Save NSE official announcements for companies in the universe (runs in a worker thread)."""
    from .fundamentals.nse_feed import match_company
    names = {i.symbol: i.name for i in equities() if i.exchange == "NSE"}
    items = _news_sources().nse_announcements()
    keep = []
    for it in items:
        sym = match_company(it["company"], names)
        if sym:
            keep.append({**it, "symbols": [sym]})
    return S.store.upsert_news(keep)


async def nse_news_loop():
    if os.environ.get("MIT_NEWS_POLL", "1") == "0":
        return
    await asyncio.sleep(10)
    while True:
        try:
            n = await asyncio.to_thread(poll_nse_announcements)
            if n:
                log.info("saved %d new NSE announcements", n)
        except Exception as e:
            log.warning("NSE announcements poll failed: %s", e)
        await asyncio.sleep(300)


BACKGROUND.append(nse_news_loop)


async def news_for(symbol: str | None) -> dict:
    from .news.impact import mood, rate
    if not symbol:
        return {"items": [], "message": "Pick a stock to see its news."}
    inst = instrument(symbol)
    now = time.time()
    items: list[dict] = []
    errors = []
    # 1) official NSE announcements saved by the background poller
    items += S.store.news_for(symbol, now - 30 * 86400)
    # 2) Google News headlines for this company (or index)
    if os.environ.get("MIT_NEWS_POLL", "1") != "0":
        try:
            items += await asyncio.to_thread(_news_sources().google_news, inst.name, symbol, NEWS_DAYS)
        except Exception as e:
            errors.append(f"Google News: {str(e)[:120]}")
    # 3) any feeds the user explicitly authorised (legacy config)
    for f in load_news_feeds(_settings.news_feeds_file):
        try:
            for it in await asyncio.to_thread(news_engine.fetch_feed, f):
                if symbol in it.symbols or inst.name.lower() in it.title.lower():
                    items.append({"id": it.id, "url": it.url, "title": it.title, "description": "", "source": it.source,
                                  "source_kind": it.source_kind, "published_ts": it.published_ts})
        except Exception as e:
            errors.append(f"{f.get('name', 'feed')}: {str(e)[:120]}")

    # rate, classify, dedupe (official filing wins over a press copy of the same story)
    out, seen = [], []
    items.sort(key=lambda i: (i.get("source_kind") != "exchange_filing", -(i.get("published_ts") or 0)))
    for it in items:
        toks = news_engine.normalise(it["title"])
        dup = next((s for s in seen if news_engine.similar(toks, s) >= 0.6), None)
        r = rate(it["title"], it.get("description") or "", it.get("source_kind", "news"), inst.name)
        cat = next((c for c, pat in news_engine.CATEGORIES if re.search(pat, (it["title"] + " " + (it.get("description") or "")).lower())), "general")
        out.append({**it, **r, "category": "exchange filing" if it.get("source_kind") == "exchange_filing" and cat == "general" else cat.replace("_", " "),
                    "repeated": dup is not None,
                    "published_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(it["published_ts"])) if it.get("published_ts") else None})
        if dup is None:
            seen.append(toks)
    out.sort(key=lambda i: -(i.get("published_ts") or 0))
    out = [i for i in out if not i["repeated"]][:60]

    # market reaction after publication (measured, separate from the interpretation)
    if inst.kind == "equity" and out:
        try:
            c5 = await get_candles(symbol, "5m", 2000)
            for i in out:
                obj = news_engine.NewsItem(i["id"], i["title"], i["url"], i.get("source") or "", i.get("source_kind") or "news",
                                           i.get("published_at"), i.get("published_ts"), [symbol])
                i["reaction"] = news_engine.reaction(obj, c5)
        except Exception:
            pass
    return {"symbol": symbol, "items": out, "mood": mood(out, now), "errors": errors,
            "sources": ["NSE announcements (official)", "Google News headlines (links to publishers)"],
            "message": "" if out else "No news found for this stock in the last 14 days."}


@app.get("/api/news", dependencies=[auth])
async def news(symbol: str | None = None):
    if symbol:
        instrument(symbol)
    return await news_for(symbol)


@app.get("/api/summary/{symbol}", dependencies=[auth])
async def stock_summary(symbol: str, lang: str = "hinglish"):
    inst = instrument(symbol)
    fund = await fundamentals_report(symbol, S.store.get_setting("score_weights")) if inst.kind == "equity" else None
    m = await mtf_for(symbol)
    n = (await news_for(symbol))["items"]
    return summary_mod.build(symbol, inst.name, inst.kind, fund, m, n, lang, S.provider.mode)


# ---------------------------------------------------------------- official XBRL filings
from fastapi import Request  # noqa: E402

from .fundamentals import official as official_mod  # noqa: E402
from .fundamentals import xbrl as xbrl_mod  # noqa: E402

MAX_XBRL_BYTES = 25 * 1024 * 1024


@app.post("/api/fundamentals/{symbol}/xbrl", dependencies=[auth])
async def import_xbrl(symbol: str, request: Request, force: bool = False):
    """Import one official XBRL file (financial results or shareholding pattern) downloaded from NSE/BSE."""
    inst = instrument(symbol)
    body = await request.body()
    if not body or len(body) > MAX_XBRL_BYTES:
        raise HTTPException(400, "empty file or larger than 25 MB")
    filename = (request.headers.get("x-filename") or "filing.xml")[:200]
    try:
        parsed = await asyncio.to_thread(xbrl_mod.parse, body)
    except Exception as e:
        raise HTTPException(422, f"Could not read {filename} as an XBRL filing: {e}")
    if not parsed["periods"] and not parsed["shareholding"]:
        raise HTTPException(422, f"{filename}: no recognisable financial-results or shareholding figures found "
                                 f"({parsed['unmatched_numeric_elements']} numeric elements not recognised).")
    file_sym = (parsed["company"].get("symbol") or "").upper()
    if file_sym and file_sym != symbol.upper() and not force:
        raise HTTPException(409, f"This filing is for {file_sym}, not {symbol}. Open {file_sym} to import it.")
    store, summary = official_mod.add_filing(S.store.get_setting(f"official:{symbol}"), parsed, filename)
    S.store.set_setting(f"official:{symbol}", store)
    _cache.pop(f"mtf:{symbol}", None)
    return {"ok": True, "symbol": inst.symbol, "filename": filename, "company_in_file": parsed["company"], **summary,
            "extracted": parsed["periods"], "shareholding": parsed["shareholding"],
            "matched_elements": parsed["matched_elements"], "unmatched_numeric_elements": parsed["unmatched_numeric_elements"]}


class Description(BaseModel):
    text: str
    source: str = "Annual report"


@app.put("/api/fundamentals/{symbol}/description", dependencies=[auth])
async def set_description(symbol: str, d: Description):
    instrument(symbol)
    if not d.text.strip():
        raise HTTPException(400, "description is empty")
    store = S.store.get_setting(f"official:{symbol}") or official_mod.empty()
    from datetime import date as _date
    store["description"] = {"text": d.text.strip()[:5000], "source": d.source.strip()[:200] or "Annual report", "date": _date.today().isoformat()}
    S.store.set_setting(f"official:{symbol}", store)
    return {"ok": True}


@app.get("/api/fundamentals/{symbol}/official", dependencies=[auth])
async def get_official(symbol: str):
    instrument(symbol)
    store = S.store.get_setting(f"official:{symbol}") or official_mod.empty()
    return {"filings": store["filings"], "periods": sorted(store["rows"]), "shareholding": sorted(store["shareholding"]),
            "description": store.get("description")}


@app.delete("/api/fundamentals/{symbol}/official", dependencies=[auth])
async def delete_official(symbol: str):
    instrument(symbol)
    S.store.set_setting(f"official:{symbol}", None)
    return {"ok": True}


# ---------------------------------------------------------------- automatic official filings (NSE RSS)
import random  # noqa: E402

from .fundamentals.nse_feed import NseFeedWatcher, match_company  # noqa: E402
from .main import BACKGROUND  # noqa: E402

_nse_watcher: NseFeedWatcher | None = None
NSE_POLL_SECONDS = 15 * 60


def run_nse_poll() -> dict:
    """One pass over NSE's Integrated Filing – Financials feed (runs in a worker thread)."""
    global _nse_watcher
    _nse_watcher = _nse_watcher or NseFeedWatcher()
    status = S.store.get_setting("nse_feed_status") or {"events": []}
    seen = set(S.store.get_setting("nse_feed_seen") or [])
    names = {i.symbol: i.name for i in equities() if i.exchange == "NSE"}
    new_items = matched = 0
    try:
        items = _nse_watcher.fetch_items()
        for it in items:
            if not it["link"] or it["link"] in seen:
                continue
            seen.add(it["link"])
            new_items += 1
            sym = match_company(it["company"], names)
            if not sym:
                continue
            ev = {"time": time.time(), "symbol": sym, "company": it["company"], "published": it["published"], "url": it["link"],
                  "kind": it["description"][:120]}
            try:
                parsed = xbrl_mod.parse(_nse_watcher.download(it["link"]))
                fsym = (parsed["company"].get("symbol") or "").upper()
                if fsym and fsym != sym:
                    ev.update(result="skipped", detail=f"filing is for {fsym}, not {sym}")
                elif not parsed["periods"] and not parsed["shareholding"]:
                    ev.update(result="skipped", detail="no recognisable figures in filing")
                else:
                    store, summary = official_mod.add_filing(S.store.get_setting(f"official:{sym}"), parsed,
                                                             it["link"].rsplit("/", 1)[-1], url=it["link"], origin="NSE feed (automatic)")
                    S.store.set_setting(f"official:{sym}", store)
                    matched += 1
                    ev.update(result="imported", periods=summary["periods_added"], consolidated=parsed["company"].get("consolidated"))
                    from . import main as _m
                    if _m.ALERTS:
                        _m.ALERTS.check_results(sym, f"Official results filed on NSE ({it['published']}).", it["link"])
            except Exception as e:
                ev.update(result="error", detail=str(e)[:200])
            status["events"] = ([ev] + status.get("events", []))[:30]
        status.update(last_poll=time.time(), last_error=None, feed_items=len(items))
    except Exception as e:
        status.update(last_poll=time.time(), last_error=str(e)[:200])
        log.warning("NSE feed poll failed: %s", e)
    status.update(new_items_last_poll=new_items, imported_last_poll=matched)
    S.store.set_setting("nse_feed_seen", list(seen)[-3000:])
    S.store.set_setting("nse_feed_status", status)
    return status


async def nse_watch_loop():
    if os.environ.get("MIT_NSE_FEED", "1") == "0":
        return
    await asyncio.sleep(15)
    while True:
        await asyncio.to_thread(run_nse_poll)
        await asyncio.sleep(NSE_POLL_SECONDS + random.uniform(0, 120))


BACKGROUND.append(nse_watch_loop)


@app.get("/api/official/feed", dependencies=[auth])
async def nse_feed_status():
    st = S.store.get_setting("nse_feed_status") or {"events": []}
    return {"enabled": os.environ.get("MIT_NSE_FEED", "1") != "0", "interval_minutes": NSE_POLL_SECONDS // 60, **st}


@app.post("/api/official/feed/check", dependencies=[auth])
async def nse_feed_check():
    return await asyncio.to_thread(run_nse_poll)


# ---------------------------------------------------------------- Screener.in Excel exports
from pathlib import Path  # noqa: E402

from .fundamentals import screener_export  # noqa: E402
from .fundamentals.nse_feed import match_company as _match_name  # noqa: E402
from .fundamentals.yahoo_fund import sector_type as _sector_type  # noqa: E402

DOWNLOADS = Path(os.environ.get("MIT_IMPORT_DIR", str(Path.home() / "Downloads")))


def import_screener_bytes(data: bytes, symbol: str | None, filename: str, exported_on: str | None = None) -> dict:
    sheet = screener_export.read_data_sheet(data)
    names = {i.symbol: i.name for i in equities() if i.exchange == "NSE"}
    file_sym = _match_name(sheet.get("company") or "", names)
    if symbol and file_sym and file_sym != symbol:
        raise HTTPException(409, f"This export is for {sheet.get('company')} ({file_sym}), not {symbol}.")
    sym = symbol or file_sym
    if not sym:
        raise HTTPException(422, f"Could not match company '{sheet.get('company')}' to a stock in the app.")
    inst = instrument(sym)
    payload = screener_export.build_payload(sheet, sym, inst.name, inst.sector, _sector_type(sym), exported_on)
    prev = S.store.load_fundamentals(sym)
    if prev and prev[0].get("valuation"):  # keep currency-free extras Screener's sheet lacks (EV/EBITDA, sector P/E, peers)
        pv = prev[0]["valuation"]
        for k in ("ev_ebitda", "sector_pe_median"):
            if payload["valuation"].get(k) is None and pv.get(k) is not None:
                payload["valuation"][k] = pv[k]
        payload["peers"] = prev[0].get("peers", [])
    S.store.save_fundamentals(sym, payload, f"screener export: {filename}")
    years = [a["period_end"] for a in payload["annual"]]
    return {"ok": True, "symbol": sym, "company_in_file": sheet.get("company"), "filename": filename,
            "years": years, "quarters": len(payload["quarterly"]),
            "latest": {k: payload["annual"][-1].get(k) for k in ("revenue", "net_profit", "eps", "equity", "total_debt", "cfo")},
            "valuation": {k: payload["valuation"].get(k) for k in ("pe", "pb", "pe_5y_median", "dividend_yield_pct")}}


@app.post("/api/fundamentals/{symbol}/screener", dependencies=[auth])
async def import_screener(symbol: str, request: Request):
    instrument(symbol)
    body = await request.body()
    if not body or len(body) > MAX_XBRL_BYTES:
        raise HTTPException(400, "empty file or larger than 25 MB")
    try:
        return await asyncio.to_thread(import_screener_bytes, body, symbol, (request.headers.get("x-filename") or "export.xlsx")[:200])
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(422, f"Could not read this as a Screener export: {e}")


def scan_downloads() -> dict:
    """Import new Screener exports (.xlsx with a 'Data Sheet' tab) saved to ~/Downloads."""
    status = S.store.get_setting("screener_watch") or {"events": [], "done": {}}
    done = status.get("done", {})
    if not DOWNLOADS.is_dir():
        status["last_error"] = f"{DOWNLOADS} not found"
        S.store.set_setting("screener_watch", status)
        return status
    cutoff = time.time() - 14 * 86400
    for f in sorted(DOWNLOADS.glob("*.xlsx"), key=lambda p: p.stat().st_mtime):
        try:
            st = f.stat()
        except OSError:
            continue
        key = f"{f.name}|{int(st.st_mtime)}"
        if st.st_mtime < cutoff or key in done or st.st_size > MAX_XBRL_BYTES or f.name.startswith("~$"):
            continue
        done[key] = time.time()
        try:
            data = f.read_bytes()
            if b"Data Sheet" not in data and b"xl/worksheets" not in data:
                continue
            r = import_screener_bytes(data, None, f.name, datetime_from_ts(st.st_mtime))
            ev = {"time": time.time(), "file": f.name, "result": "imported", "symbol": r["symbol"], "years": len(r["years"])}
        except HTTPException as e:
            ev = {"time": time.time(), "file": f.name, "result": "skipped", "detail": str(e.detail)[:200]}
        except ValueError as e:  # not a Screener export: ignore quietly
            if "Data Sheet" in str(e):
                continue
            ev = {"time": time.time(), "file": f.name, "result": "error", "detail": str(e)[:200]}
        except Exception as e:
            ev = {"time": time.time(), "file": f.name, "result": "error", "detail": str(e)[:200]}
        status["events"] = ([ev] + status.get("events", []))[:30]
    status.update(done=dict(list(done.items())[-500:]), last_scan=time.time(), folder=str(DOWNLOADS), last_error=None)
    S.store.set_setting("screener_watch", status)
    return status


def datetime_from_ts(ts: float) -> str:
    from datetime import date as _d
    return _d.fromtimestamp(ts).isoformat()


async def screener_watch_loop():
    if os.environ.get("MIT_SCREENER_WATCH", "1") == "0":
        return
    await asyncio.sleep(5)
    while True:
        try:
            await asyncio.to_thread(scan_downloads)
        except Exception as e:
            log.warning("screener watch failed: %s", e)
        await asyncio.sleep(10)


BACKGROUND.append(screener_watch_loop)


@app.get("/api/screener/watch", dependencies=[auth])
async def screener_watch_status():
    st = S.store.get_setting("screener_watch") or {"events": []}
    st.pop("done", None)
    return {"enabled": os.environ.get("MIT_SCREENER_WATCH", "1") != "0", "folder": str(DOWNLOADS), **st}


# ---------------------------------------------------------------- alerts
from . import main as _main  # noqa: E402
from .alerts import KINDS as ALERT_KINDS  # noqa: E402


class AlertIn(BaseModel):
    symbol: str
    kind: str
    value: float | None = None
    repeat: bool = False


@app.get("/api/alerts", dependencies=[auth])
async def list_alerts(symbol: str | None = None):
    rules = _main.ALERTS.rules()
    if symbol:
        rules = [r for r in rules if r["symbol"] == symbol]
    return {"kinds": ALERT_KINDS, "rules": rules, "events": _main.ALERTS.events()[:30]}


@app.post("/api/alerts", dependencies=[auth])
async def add_alert(a: AlertIn):
    instrument(a.symbol)
    try:
        return _main.ALERTS.add(a.symbol, a.kind, a.value, a.repeat)
    except ValueError as e:
        raise HTTPException(400, str(e))


@app.delete("/api/alerts/{rule_id}", dependencies=[auth])
async def delete_alert(rule_id: str):
    _main.ALERTS.remove(rule_id)
    return {"ok": True}


async def news_alert_loop():
    if os.environ.get("MIT_NEWS_POLL", "1") == "0":
        return
    await asyncio.sleep(30)
    while True:
        try:
            syms = {r["symbol"] for r in _main.ALERTS.rules() if r["active"] and r["kind"] == "news_strong"}
            for sym in syms:
                data = await news_for(sym)
                _main.ALERTS.check_news(sym, data["items"])
        except Exception as e:
            log.warning("news alerts check failed: %s", e)
        await asyncio.sleep(300)


BACKGROUND.append(news_alert_loop)
