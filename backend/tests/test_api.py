import json
import os
from pathlib import Path

import pytest

os.environ["MIT_API_TOKEN"] = "test-token"
os.environ["MIT_PROVIDER"] = "demo"
os.environ["MIT_DB_PATH"] = ":memory:"
os.environ["MIT_AUTO_FUNDAMENTALS"] = "0"  # no network in tests
os.environ["MIT_NSE_FEED"] = "0"
os.environ["MIT_NEWS_POLL"] = "0"
os.environ["MIT_SCREENER_WATCH"] = "0"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402

H = {"Authorization": "Bearer test-token"}


@pytest.fixture(scope="module")
def client():
    with TestClient(app) as c:
        yield c


def test_requires_token(client):
    assert client.get("/api/status").status_code == 401
    assert client.get("/api/status", headers={"Authorization": "Bearer wrong"}).status_code == 401


def test_status_is_labelled_demo(client):
    s = client.get("/api/status", headers=H).json()
    assert s["provider"]["mode"] == "demo" and "synthetic" in s["disclaimer"]


def test_quotes_and_candles(client):
    q = client.get("/api/quotes?symbols=INFY,NIFTY%2050", headers=H).json()
    assert q["INFY"]["status"] == "demo" and q["INFY"]["change"] == pytest.approx(q["INFY"]["ltp"] - q["INFY"]["prev_close"], abs=0.02)
    for tf in ("1m", "5m", "15m", "1h", "4h", "1d", "1w", "1M"):
        c = client.get(f"/api/candles/INFY?tf={tf}&bars=50", headers=H).json()
        assert c["mode"] == "demo" and 0 < len(c["bars"]) <= 50
        ts = [b["time"] for b in c["bars"]]
        assert ts == sorted(ts)
    assert client.get("/api/candles/INFY?tf=7m", headers=H).status_code == 400
    assert client.get("/api/candles/NOPE?tf=1d", headers=H).status_code == 404


def test_search_and_watchlists(client):
    assert client.get("/api/search?q=infos", headers=H).json()[0]["symbol"] == "INFY"
    r = client.put("/api/watchlists", headers=H, json={"name": "Mine", "symbols": ["INFY", "TCS"]})
    assert r.status_code == 200
    assert client.put("/api/watchlists", headers=H, json={"name": "Bad", "symbols": ["XXXX"]}).status_code == 400
    assert any(w["name"] == "Mine" and w["symbols"] == ["INFY", "TCS"] for w in client.get("/api/watchlists", headers=H).json())


def test_analytics_endpoints(client):
    s = client.get("/api/smc/INFY?tf=1d", headers=H).json()
    assert {"structure_events", "order_blocks", "fvgs", "sweeps", "premium_discount", "levels", "range52"} <= s.keys()
    m = client.get("/api/mtf/INFY", headers=H).json()
    assert len(m["timeframes"]) == 4 and m["combined"]["status"]
    idx = client.get("/api/index/NIFTY%20IT", headers=H).json()
    assert idx["available"] and "EQUAL-WEIGHT" in idx["contribution"]["method"]
    assert client.get("/api/index/SENSEX", headers=H).json()["available"] is False
    b = client.get("/api/breadth", headers=H).json()
    assert b["advances"] + b["declines"] + b["unchanged"] == 50


def test_scanner_explains_matches(client):
    r = client.get("/api/scanner?tf=1d&sector=Information%20Technology&with_mtf=false", headers=H).json()
    assert r["results"] and "not forecasts" in r["disclaimer"]
    for row in r["results"]:
        assert len(row["reasons"]) == len(row["matched"])
        assert any(n["condition"] == "news_reaction" for n in row["not_evaluated"])


def test_fundamentals_unavailable_and_import(client):
    r = client.get("/api/fundamentals/INFY", headers=H).json()
    assert r["available"] is False and r["score"]["score"] is None
    bad = client.post("/api/fundamentals/import", headers=H, json={"symbol": "INFY"})
    assert bad.status_code == 422
    fx = json.loads((Path(__file__).parent / "fixtures" / "democo.json").read_text())
    fx["symbol"] = "TCS"
    assert client.post("/api/fundamentals/import", headers=H, json=fx).status_code == 200
    r = client.get("/api/fundamentals/TCS", headers=H).json()
    assert r["available"] and r["score"]["score"] is not None


def test_summary_tags_every_line(client):
    s = client.get("/api/summary/DEMOCO?lang=hinglish", headers=H).json()
    assert s["language"] == "Hinglish"
    assert all(line["kind"] in {"fact", "calculated", "interpretation"} for line in s["lines"])
    assert any("DEMO" in line["text"] for line in s["lines"] if line["kind"] == "interpretation")


def test_websocket_auth(client):
    with pytest.raises(Exception):
        with client.websocket_connect("/ws/quotes?symbols=INFY") as ws:
            ws.receive_json()
    with client.websocket_connect("/ws/quotes?symbols=INFY", subprotocols=["mit.v1", "token.test-token"]) as ws:
        msg = ws.receive_json()
        assert msg["type"] == "quotes" and msg["data"]["INFY"]["status"] == "demo"


def test_add_custom_instrument_and_search(client):
    r = client.post("/api/universe/custom", headers=H, json={"symbol": "irctc"})
    assert r.status_code == 200 and r.json()["symbol"] == "IRCTC"  # demo provider prices any symbol
    assert any(i["symbol"] == "IRCTC" for i in client.get("/api/universe", headers=H).json())
    assert client.get("/api/search?q=IRCTC", headers=H).json()[0]["symbol"] == "IRCTC"
    assert client.post("/api/universe/custom", headers=H, json={"symbol": ""}).status_code == 400
    r = client.put("/api/watchlists", headers=H, json={"name": "My list", "symbols": ["IRCTC", "INFY"]})
    assert r.status_code == 200
