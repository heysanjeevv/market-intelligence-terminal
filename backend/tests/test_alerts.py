"""Alert rules: price levels (one-shot), daily move (once per day), strong news, results; delivery via sinks."""
import time

import pytest

from app import alerts as alerts_mod
from app.alerts import Alerts
from app.db import Store
from app.providers.base import Quote


def q(sym, ltp, prev):
    return Quote(sym, ltp, prev, 0, exchange_ts=time.time())


@pytest.fixture()
def al():
    got = []
    alerts_mod.SINKS.append(got.append)
    a = Alerts(Store(":memory:"))
    yield a, got
    alerts_mod.SINKS.remove(got.append)


def test_price_alert_fires_once(al):
    a, got = al
    a.add("INFY", "price_above", 1500)
    assert a.check_quotes({"INFY": q("INFY", 1490, 1480)}) == []
    ev = a.check_quotes({"INFY": q("INFY", 1501, 1480)})
    assert len(ev) == 1 and "above 1,500.00" in ev[0]["title"] and got[-1]["symbol"] == "INFY"
    assert a.check_quotes({"INFY": q("INFY", 1510, 1480)}) == []  # one-shot: now inactive
    assert a.rules()[0]["active"] is False


def test_move_alert_once_per_day(al):
    a, _ = al
    a.add("TCS", "move_pct", 3)
    assert a.check_quotes({"TCS": q("TCS", 102, 100)}) == []
    assert len(a.check_quotes({"TCS": q("TCS", 96.5, 100)})) == 1
    assert a.check_quotes({"TCS": q("TCS", 95, 100)}) == []  # already fired today


def test_news_and_results_alerts(al):
    a, got = al
    a.add("INFY", "news_strong")
    a.add("INFY", "results")
    newer = time.time() + 10
    items = [{"title": "Infosys routine filing", "impact": "neutral", "published_ts": newer},
             {"title": "Infosys profit jumps to record high", "impact": "strong positive", "published_ts": newer, "url": "u"}]
    ev = a.check_news("INFY", items)
    assert len(ev) == 1 and ev[0]["impact"] == "strong positive"
    assert a.check_news("INFY", items) == []  # not repeated for the same story
    assert len(a.check_results("INFY", "Official results filed")) == 1
    assert len(a.events()) == 2 and len(got) >= 2


def test_validation_and_remove(al):
    a, _ = al
    with pytest.raises(ValueError):
        a.add("INFY", "price_above", None)
    with pytest.raises(ValueError):
        a.add("INFY", "nonsense", 1)
    r = a.add("INFY", "price_below", 1000)
    a.remove(r["id"])
    assert a.rules() == []


def test_alerts_api():
    import os
    os.environ.setdefault("MIT_API_TOKEN", "test-token")
    from fastapi.testclient import TestClient
    from app.main import app
    H = {"Authorization": "Bearer test-token"}
    with TestClient(app) as c:
        r = c.post("/api/alerts", headers=H, json={"symbol": "INFY", "kind": "price_above", "value": 99999})
        assert r.status_code == 200
        assert c.post("/api/alerts", headers=H, json={"symbol": "INFY", "kind": "price_above"}).status_code == 400
        lst = c.get("/api/alerts?symbol=INFY", headers=H).json()
        assert any(x["id"] == r.json()["id"] for x in lst["rules"]) and "price_above" in lst["kinds"]
        assert c.delete(f"/api/alerts/{r.json()['id']}", headers=H).status_code == 200
