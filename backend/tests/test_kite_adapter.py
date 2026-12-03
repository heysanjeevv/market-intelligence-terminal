"""Kite adapter against a mocked HTTP transport (no live account)."""
import asyncio

import httpx
import pytest

from app.providers.base import ProviderError
from app.providers.kite import KiteProvider

INSTR = "instrument_token,exchange_token,tradingsymbol,name,last_price,expiry,strike,tick_size,lot_size,instrument_type,segment,exchange\n408065,1594,INFY,INFOSYS,0,,0,0.05,1,EQ,NSE,NSE\n256265,1001,NIFTY 50,NIFTY 50,0,,0,0,0,EQ,INDICES,NSE\n"


def handler(calls):
    def h(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        assert req.headers["Authorization"] == "token k:t" and req.headers["X-Kite-Version"] == "3"
        p = req.url.path
        if p.startswith("/instruments/") and "historical" not in p:
            return httpx.Response(200, text=INSTR if p.endswith("NSE") else "instrument_token,tradingsymbol\n")
        if "historical" in p:
            return httpx.Response(200, json={"status": "success", "data": {"candles": [
                ["2025-10-13T09:15:00+0530", 100, 101, 99, 100.5, 1000],
                ["2025-10-13T10:15:00+0530", 100.5, 102, 100, 101.5, 1500],
                ["2025-10-13T11:15:00+0530", 101.5, 103, 101, 102.5, 900]]}})
        if p == "/quote":
            return httpx.Response(200, json={"status": "success", "data": {"NSE:INFY": {
                "last_price": 1500.5, "volume": 12345, "ohlc": {"close": 1490.0}, "last_trade_time": "2025-10-13 15:29:59"}}})
        return httpx.Response(404)
    return h


def make(calls, status=None):
    tr = httpx.MockTransport(handler(calls) if status is None else (lambda r: httpx.Response(status, text="x")))
    return KiteProvider("k", "t", set(), client=httpx.AsyncClient(base_url="https://api.kite.trade", transport=tr))


def test_candles_and_quotes():
    calls = []
    k = make(calls)
    c = asyncio.run(k.candles("INFY", "1h", 10))
    assert len(c) == 3 and c.mode == "live" and c.c[-1] == 102.5
    h4 = asyncio.run(k.candles("INFY", "4h", 10))
    assert len(h4) == 1 and h4.v[0] == 3400
    q = asyncio.run(k.quotes(["INFY"]))["INFY"]
    assert q.ltp == 1500.5 and q.prev_close == 1490.0 and q.exchange_ts is not None


def test_expired_session_is_reported():
    k = make([], status=403)
    with pytest.raises(ProviderError, match="expired"):
        asyncio.run(k.quotes(["INFY"]))


def test_unknown_symbol():
    k = make([])
    with pytest.raises(ProviderError, match="not found"):
        asyncio.run(k.candles("NOPE", "1d"))
