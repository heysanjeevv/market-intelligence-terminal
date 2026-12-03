"""Yahoo + Angel One adapters (mocked HTTP) and the data-source settings API (mocked keychain)."""
import asyncio
import json
import os

import httpx
import keyring
import pytest

os.environ.setdefault("MIT_API_TOKEN", "test-token")
os.environ.setdefault("MIT_PROVIDER", "demo")
os.environ.setdefault("MIT_DB_PATH", ":memory:")
os.environ.setdefault("MIT_AUTO_FUNDAMENTALS", "0")
os.environ.setdefault("MIT_NSE_FEED", "0")
os.environ.setdefault("MIT_NEWS_POLL", "0")
os.environ.setdefault("MIT_SCREENER_WATCH", "0")

from app.providers.angel import AngelProvider, totp  # noqa: E402
from app.providers.base import ProviderError  # noqa: E402
from app.providers.yahoo import YahooProvider, ysym  # noqa: E402


# ---------------- Yahoo
def test_symbol_mapping():
    assert ysym("INFY") == "INFY.NS" and ysym("NIFTY 50") == "^NSEI" and ysym("M&M") == "M&M.NS" and ysym("SENSEX") == "^BSESN"


def yahoo_handler(req: httpx.Request) -> httpx.Response:
    if req.url.path == "/v7/finance/spark":
        syms = req.url.params["symbols"].split(",")
        return httpx.Response(200, json={"spark": {"result": [
            {"symbol": s, "response": [{"meta": {"regularMarketPrice": 101.0, "chartPreviousClose": 100.0, "regularMarketTime": 1_700_000_000,
                                                 "regularMarketVolume": 555}}]} for s in syms]}})
    if req.url.path.startswith("/v8/finance/chart/"):
        t0 = 1_764_560_700
        return httpx.Response(200, json={"chart": {"result": [{"timestamp": [t0 + 3600 * i for i in range(6)], "indicators": {"quote": [{
            "open": [1, 2, 3, 4, 5, 6], "high": [2, 3, 4, 5, 6, 7], "low": [0.5, 1, 2, 3, 4, 5], "close": [1.5, 2.5, 3.5, 4.5, 5.5, None],
            "volume": [10, 20, 30, 40, 50, 60]}]}}], "error": None}})
    return httpx.Response(404)


def test_yahoo_quotes_and_candles():
    y = YahooProvider(client=httpx.AsyncClient(base_url="https://query1.finance.yahoo.com", transport=httpx.MockTransport(yahoo_handler)))
    q = asyncio.run(y.quotes(["INFY", "NIFTY 50"]))
    assert q["INFY"].change_pct == pytest.approx(1.0) and q["INFY"].mode == "delayed" and "unofficial" in q["INFY"].source
    assert q["NIFTY 50"].exchange_ts == 1_700_000_000
    c = asyncio.run(y.candles("INFY", "1h"))
    assert len(c) == 5 and c.c[-1] == 5.5  # bar with null close dropped
    assert len(asyncio.run(y.candles("INFY", "4h"))) == 2  # 09:15–13:15, 13:15–


def test_yahoo_rate_limit_raises_provider_error():
    y = YahooProvider(client=httpx.AsyncClient(base_url="https://x", transport=httpx.MockTransport(lambda r: httpx.Response(429))))
    y_retry_sleep = asyncio.sleep
    with pytest.raises(ProviderError, match="429"):
        asyncio.run(y.quotes(["INFY"]))
    assert y_retry_sleep


# ---------------- Angel One
def test_totp_rfc6238_vector():
    # RFC 6238 test secret "12345678901234567890" (base32 below), T=59s → 94287082 (8 digits) → 287082 (6 digits)
    assert totp("GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", at=59) == "287082"


MASTER = [{"token": "1594", "symbol": "INFY-EQ", "name": "INFY", "exch_seg": "NSE", "instrumenttype": ""},
          {"token": "99926000", "symbol": "Nifty 50", "name": "NIFTY", "exch_seg": "NSE", "instrumenttype": "AMXIDX"}]


def angel_handler(calls):
    def h(req: httpx.Request) -> httpx.Response:
        calls.append(req)
        p = req.url.path
        assert req.headers["X-PrivateKey"] == "key"
        if p.endswith("loginByPassword"):
            body = json.loads(req.content)
            assert body["clientcode"] == "C1" and len(body["totp"]) == 6
            return httpx.Response(200, json={"status": True, "data": {"jwtToken": "JWT"}})
        assert req.headers["Authorization"] == "Bearer JWT"
        if p.endswith("/quote/"):
            body = json.loads(req.content)
            assert body["exchangeTokens"] == {"NSE": ["1594", "99926000"]}
            return httpx.Response(200, json={"status": True, "data": {"fetched": [
                {"exchange": "NSE", "symbolToken": "1594", "ltp": 1500.0, "close": 1480.0, "tradeVolume": 999, "exchFeedTime": "13-Oct-2025 15:29:59"},
                {"exchange": "NSE", "symbolToken": "99926000", "ltp": 25000.0, "close": 24900.0, "tradeVolume": 0, "exchFeedTime": "13-Oct-2025 15:30:00"}]}})
        if p.endswith("getCandleData"):
            return httpx.Response(200, json={"status": True, "data": [
                ["2025-10-13T09:15:00+05:30", 100, 101, 99, 100.5, 1000], ["2025-10-14T09:15:00+05:30", 100.5, 102, 100, 101.5, 1500]]})
        return httpx.Response(404)
    return h


def make_angel(calls, handler=None):
    master = httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(200, json=MASTER)))
    api = httpx.AsyncClient(base_url="https://apiconnect.angelone.in", transport=httpx.MockTransport(handler or angel_handler(calls)))
    return AngelProvider("key", "C1", "1234", "GEZDGNBVGY3TQOJQGEZDGNBVGY3TQOJQ", client=api, master_client=master)


def test_angel_login_quotes_candles():
    calls = []
    a = make_angel(calls)
    q = asyncio.run(a.quotes(["INFY", "NIFTY 50", "UNKNOWN"]))
    assert q["INFY"].ltp == 1500.0 and q["INFY"].prev_close == 1480.0 and q["NIFTY 50"].ltp == 25000.0 and "UNKNOWN" not in q
    c = asyncio.run(a.candles("INFY", "1d"))
    assert len(c) == 2 and c.c[-1] == 101.5
    assert sum(1 for r in calls if r.url.path.endswith("loginByPassword")) == 1  # session reused


def test_angel_login_failure_is_reported():
    a = make_angel([], handler=lambda r: httpx.Response(200, json={"status": False, "message": "Invalid totp"}))
    with pytest.raises(ProviderError, match="Invalid totp"):
        asyncio.run(a.quotes(["INFY"]))


def test_angel_missing_credentials(monkeypatch):
    monkeypatch.setattr(keyring, "get_password", lambda s, k: None)
    with pytest.raises(ProviderError, match="missing"):
        AngelProvider.from_keychain()


# ---------------- data-source settings API
@pytest.fixture()
def fake_keychain(monkeypatch):
    store = {}
    monkeypatch.setattr(keyring, "get_password", lambda s, k: store.get(k))
    monkeypatch.setattr(keyring, "set_password", lambda s, k, v: store.__setitem__(k, v))
    def delete(s, k):
        if k not in store:
            raise keyring.errors.PasswordDeleteError()
        del store[k]
    monkeypatch.setattr(keyring, "delete_password", delete)
    return store


def test_provider_settings_api(fake_keychain):
    from fastapi.testclient import TestClient
    from app.main import app
    H = {"Authorization": "Bearer test-token"}
    with TestClient(app) as c:
        info = c.get("/api/provider", headers=H).json()
        angel = next(p for p in info["providers"] if p["id"] == "angel")
        assert not angel["configured"] and {f["key"] for f in angel["fields"]} == {"angel_api_key", "angel_client_code", "angel_pin", "angel_totp_secret"}
        # write-only: saved values go to the keychain and are never echoed back
        r = c.post("/api/provider/credentials", headers=H, json={"fields": {"angel_api_key": "SECRET123", "angel_pin": "9999"}})
        assert r.status_code == 200 and "SECRET123" not in r.text
        assert fake_keychain["angel_api_key"] == "SECRET123"
        info = c.get("/api/provider", headers=H)
        assert "SECRET123" not in info.text and "9999" not in info.text
        a2 = next(p for p in info.json()["providers"] if p["id"] == "angel")
        assert [f["is_set"] for f in a2["fields"]] == [True, False, True, False]
        assert c.post("/api/provider/credentials", headers=H, json={"fields": {"evil_key": "x"}}).status_code == 400
        # switching to an unconfigured provider fails and keeps the current one
        r = c.put("/api/provider", headers=H, json={"id": "angel"})
        assert r.status_code == 400 and "missing" in r.json()["detail"]
        assert c.get("/api/provider", headers=H).json()["active"] == "demo"
        assert c.put("/api/provider", headers=H, json={"id": "demo"}).json()["active"] == "demo"
        assert c.delete("/api/provider/credentials/angel", headers=H).status_code == 200
        assert "angel_api_key" not in fake_keychain
        assert c.post("/api/provider/credentials", json={"fields": {}}).status_code == 401


def test_angel_rate_limit_backoff_then_success(monkeypatch):
    import app.providers.angel as angel_mod
    async def fast_sleep(_s):
        return None
    monkeypatch.setattr(angel_mod.asyncio, "sleep", fast_sleep)
    calls = {"hist": 0}

    def h(req: httpx.Request) -> httpx.Response:
        p = req.url.path
        if p.endswith("loginByPassword"):
            return httpx.Response(200, json={"status": True, "data": {"jwtToken": "JWT"}})
        if p.endswith("getCandleData"):
            calls["hist"] += 1
            if calls["hist"] <= 2:
                return httpx.Response(403, text="Access denied because of exceeding access rate")
            return httpx.Response(200, json={"status": True, "data": [["2025-10-13T09:15:00+05:30", 1, 2, 0.5, 1.5, 10]]})
        return httpx.Response(404)
    a = make_angel([], handler=h)

    async def run():
        # three concurrent requests for the same series → serialised, fetched once, then served from cache
        return await asyncio.gather(*(a.candles("INFY", "1d") for _ in range(3)))
    out = asyncio.run(run())
    assert all(len(c) == 1 for c in out) and calls["hist"] == 3  # 2 rate-limited + 1 success, no duplicates


def test_angel_non_rate_error_not_retried_as_rate_limit():
    def h(req):
        if req.url.path.endswith("loginByPassword"):
            return httpx.Response(200, json={"status": True, "data": {"jwtToken": "JWT"}})
        return httpx.Response(200, json={"status": False, "message": "Unable to generate data for token"})
    a = make_angel([], handler=h)
    with pytest.raises(ProviderError, match="Unable to generate"):
        asyncio.run(a.candles("INFY", "1d"))


# ---------------- Angel live stream (local fake SmartAPI WebSocket server)
import struct as _struct


def _packet(token: str, ltp_paise: int, close_paise: int, volume: int, ts_ms: int = 1_760_000_000_000) -> bytes:
    b = bytearray(123)
    b[0], b[1] = 2, 1
    b[2:2 + len(token)] = token.encode()
    _struct.pack_into("<qqq", b, 27, 1, ts_ms, ltp_paise)
    _struct.pack_into("<q", b, 67, volume)
    _struct.pack_into("<q", b, 115, close_paise)
    return bytes(b)


def test_parse_tick_layout():
    t = AngelProvider.parse_tick(_packet("1594", 150050, 148000, 12345))
    assert t["token"] == "1594" and t["ltp"] == pytest.approx(1500.50) and t["close"] == pytest.approx(1480.0) and t["volume"] == 12345
    ltp_only = AngelProvider.parse_tick(_packet("1594", 150050, 0, 0)[:51])
    assert ltp_only["ltp"] == pytest.approx(1500.50) and "close" not in ltp_only
    assert AngelProvider.parse_tick(b"short") is None


def test_angel_ticks_stream_from_fake_server():
    import websockets

    seen = {}

    async def handler(ws):
        seen["headers"] = dict(ws.request.headers)
        sub = json.loads(await ws.recv())
        seen["sub"] = sub
        await ws.send(_packet("1594", 150050, 148000, 100))
        await ws.send(_packet("99926000", 2500000, 2490000, 0))
        await ws.send(_packet("1594", 150100, 148000, 120))
        await ws.close()

    async def run():
        async with websockets.serve(handler, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]

            def h(req):
                if req.url.path.endswith("loginByPassword"):
                    return httpx.Response(200, json={"status": True, "data": {"jwtToken": "JWT", "feedToken": "FEED"}})
                return httpx.Response(404)
            a = make_angel([], handler=h)
            a.ws_url = f"ws://127.0.0.1:{port}"
            got = []
            try:
                async for batch in a.ticks(["INFY", "NIFTY 50"]):
                    got.append(batch)
            except Exception:
                pass  # server closes after 3 packets
            return got
    got = asyncio.run(run())
    assert seen["headers"]["x-feed-token"] == "FEED" and seen["headers"]["authorization"] == "JWT"
    assert seen["sub"]["params"]["mode"] == 2 and {"exchangeType": 1, "tokens": ["1594", "99926000"]} in seen["sub"]["params"]["tokenList"]
    assert [list(b)[0] for b in got] == ["INFY", "NIFTY 50", "INFY"]
    assert got[-1]["INFY"].ltp == pytest.approx(1501.0) and got[-1]["INFY"].prev_close == pytest.approx(1480.0)


def test_hub_fans_out_one_feed_to_many_clients():
    from app.providers.demo import DemoProvider
    from app.quote_hub import QuoteHub

    async def run():
        hub = QuoteHub(lambda: prov)
        c1, q1 = hub.subscribe(["INFY", "TCS"])
        c2, q2 = hub.subscribe(["TCS"])
        task = asyncio.create_task(hub.run())
        k1, p1 = await asyncio.wait_for(q1.get(), 3)
        k2, p2 = await asyncio.wait_for(q2.get(), 3)
        task.cancel()
        return p1, p2, hub.mode
    prov = DemoProvider()
    p1, p2, mode = asyncio.run(run())
    assert set(p1) == {"INFY", "TCS"} and set(p2) == {"TCS"} and mode == "poll"
