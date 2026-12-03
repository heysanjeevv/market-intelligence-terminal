import copy
import json
from datetime import date
from pathlib import Path

import httpx
import pytest

from app.fundamentals import metrics, scoring
from app.fundamentals.service import build, validate
from app.news import engine as ne

FIX = json.loads((Path(__file__).parent / "fixtures" / "democo.json").read_text())


def test_metric_formulas():
    rows = [{"period": "FY1", "period_end": "2020-03-31", "revenue": 100, "ebitda": 20, "ebit": 15, "net_profit": 10, "equity": 50, "total_debt": 25,
             "interest": 3, "cfo": 12, "capex": 4, "eps": 2, "dps": 1, "receivables": 10},
            {"period": "FY2", "period_end": "2021-03-31", "revenue": 120, "ebitda": 24, "ebit": 18, "net_profit": 12, "equity": 70, "total_debt": 25,
             "interest": 3, "cfo": 15, "capex": 5, "eps": 2.4, "dps": 1, "receivables": 12}]
    m = metrics.annual_metrics(rows)
    assert m[1]["roe"] == pytest.approx(12 / 60 * 100)                 # avg equity (50+70)/2
    assert m[1]["roce"] == pytest.approx(18 / ((75 + 95) / 2) * 100)
    assert m[1]["de"] == pytest.approx(25 / 70)
    assert m[1]["interest_coverage"] == pytest.approx(6)
    assert m[1]["fcf"] == pytest.approx(10)
    assert m[1]["revenue_growth"] == pytest.approx(20)
    assert m[1]["receivable_days"] == pytest.approx(12 / 120 * 365)
    assert metrics.cagr(100, 133.1, 3) == pytest.approx(10, abs=1e-6)
    assert metrics.cagr(-5, 10, 3) is None


def test_lin_subscore_handles_reversed_thresholds():
    assert scoring.lin(0.1, 1.5, 0.1) == 1.0 and scoring.lin(1.5, 1.5, 0.1) == 0.0
    assert scoring.lin(0.8, 1.5, 0.1) == pytest.approx(0.5)


def test_no_score_without_essential_data():
    p = copy.deepcopy(FIX)
    p["annual"] = p["annual"][:2]
    r = build(p, "now")
    assert r["score"]["score"] is None and "Essential" in r["score"]["reason"]


def test_fixture_score_and_red_flags_are_independent():
    r = build(FIX, "now")
    assert 0 <= r["score"]["score"] <= 100 and r["score"]["confidence"] == 100
    titles = {f["title"] for f in r["red_flags"]}
    assert "Profit rising while operating cash flow falls" in titles   # flag shown despite good score
    assert "Expensive versus own history" in titles
    assert any(c["name"] == "valuation" and c["points"] < 0.5 * c["weight"] for c in r["score"]["components"])


def test_missing_metrics_reduce_confidence_and_weights_are_configurable():
    p = copy.deepcopy(FIX)
    p.pop("valuation")
    r = build(p, "now")
    assert r["score"]["confidence"] < 100 and "Valuation attractiveness" in r["score"]["redistributed"]
    r2 = build(FIX, "now", weights={"valuation": 0})
    assert r2["score"]["score"] != build(FIX, "now")["score"]["score"]


def test_bank_uses_financial_metrics():
    p = copy.deepcopy(FIX)
    p["sector_type"] = "bank"
    for i, row in enumerate(p["annual"]):
        row.update(gnpa_pct=3.0 - 0.2 * i, nnpa_pct=1.0 - 0.07 * i, car_pct=16, nim_pct=3.8, roa_pct=1.1 + 0.05 * i)
    r = build(p, "now")
    names = {m["key"] for c in r["score"]["components"] for m in c["metrics"]}
    assert {"gnpa", "car", "nnpa"} <= names and "de" not in names
    cf = next(c for c in r["score"]["components"] if c["name"] == "cash_flow_quality")
    assert cf["not_applicable"] and cf["points"] is None
    assert not any(row["key"] == "roce" for row in r["metric_table"]["rows"])


def test_coffee_can_requires_ten_years():
    p = copy.deepcopy(FIX)
    p["annual"] = p["annual"][-6:]
    s = next(x for x in build(p, "now")["strategies"] if x["name"] == "Coffee Can")
    assert any("10 years" in m["rule"] for m in s["missing"])


def test_validation_rejects_unsourced_rows():
    p = copy.deepcopy(FIX)
    p["annual"][0]["source"] = "nope"
    assert any("not in sources" in e for e in validate(p))


def test_stale_data_flag():
    from app.fundamentals import redflags
    ms = metrics.annual_metrics(FIX["annual"])
    st = metrics.summary_stats(ms)
    fl = redflags.flags("industrial", ms, st, scoring.inputs(st, FIX["valuation"], FIX["shareholding"]), FIX, today=date(2027, 1, 1))
    assert any(f["title"] == "Stale annual data" for f in fl)


# ---------------- news
def test_classify_and_dedupe():
    names = {"INFY": "Infosys", "TCS": "Tata Consultancy Services"}
    a = ne.NewsItem("1", "Infosys bags $1.5 billion order from European bank", "u1", "S", "news", None, 1.0, [])
    b = ne.NewsItem("2", "Infosys bags $1.5 bn order from European bank, shares rise", "u2", "S2", "news", None, 2.0, [])
    c = ne.NewsItem("3", "RBI keeps repo rate unchanged; Sensex flat", "u3", "S", "news", None, 3.0, [])
    items = ne.dedupe([ne.classify(x, names, {}) for x in (a, b, c)])
    assert items[0].symbols == ["INFY"] and items[0].category == "order_win" and items[0].tone == "positive"
    assert items[1].repeated and items[1].duplicate_of == "1"
    assert items[2].scope == "market-wide" and items[2].category == "regulatory"


RSS = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>t</title>
<item><title>Infosys Q2 results: net profit rises 12%</title><link>https://ex.test/a</link><pubDate>Mon, 13 Oct 2025 10:00:00 GMT</pubDate></item>
<item><title>No link item</title></item></channel></rss>"""


def test_rss_adapter(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, **kw: httpx.Response(200, content=RSS, request=httpx.Request("GET", url)))
    items = ne.fetch_feed({"name": "Test", "url": "https://ex.test/rss", "authorized": True})
    assert len(items) == 1 and items[0].published_at == "2025-10-13T10:00:00Z"


def test_rss_adapter_http_error(monkeypatch):
    monkeypatch.setattr(httpx, "get", lambda url, **kw: httpx.Response(503, request=httpx.Request("GET", url)))
    with pytest.raises(httpx.HTTPStatusError):
        ne.fetch_feed({"name": "Test", "url": "https://ex.test/rss"})


def test_only_authorised_feeds_are_used(tmp_path):
    from app.config import load_news_feeds
    f = tmp_path / "f.json"
    f.write_text(json.dumps({"feeds": [{"url": "https://a", "authorized": True}, {"url": "https://b", "authorized": False}, {"url": "https://c"}]}))
    assert [x["url"] for x in load_news_feeds(str(f))] == ["https://a"]


# ---------------- impact rating (strong positive … strong negative)
from app.news.impact import mood as news_mood, rate as impact_rate  # noqa: E402


@pytest.mark.parametrize("title,expected", [
    ("Infosys Q2 results: net profit jumps 18% to record high, beats estimates", "strong positive"),
    ("Infosys bags $1.5 billion order from European bank", "positive"),
    ("Infosys has informed the Exchange about Schedule of Analyst Meet", "neutral"),
    ("Nifty IT falls over 1% as Tech Mahindra, Persistent, Infosys slide; Indian IT stocks buck global AI rally", "negative"),
    ("Infosys CEO resigns; brokerages downgrade stock", "strong negative"),
    ("ED raids company premises over money laundering; shares crash 12%", "strong negative"),
])
def test_impact_levels(title, expected):
    assert impact_rate(title)["impact"] == expected


def test_market_wide_headline_never_strong():
    r = impact_rate("Sensex surges 1,188 points; Infosys among top gainers, rally continues")
    assert r["impact"] == "positive" and r["market_wide"]


def test_mood_weights_recent_items():
    now = 1_800_000_000.0
    items = [dict(impact_rate("Infosys bags big order"), published_ts=now - 3600),
             dict(impact_rate("Infosys net profit jumps to record high"), published_ts=now - 7200),
             dict(impact_rate("Infosys shares fall"), published_ts=now - 12 * 86400)]
    m = news_mood(items, now)
    assert m["mood"] in ("positive", "strong positive") and m["considered"] == 3


@pytest.mark.parametrize("title,expected", [
    ("Top gainers and losers, Nov 27: Shriram Finance falls 4%, Bajaj Auto, HCLTech down 3%, BEL up 2%", "negative"),
    ("Market wrap: BEL, JSW Steel, Bajaj Auto top gainers and losers on Nifty", "neutral"),
    ("Sensex surges 500 pts; Bajaj Auto up 4%, Tata Steel down 2%", "positive"),
    ("Bajaj Auto Ltd. Sees Sharp Open Interest Surge Amidst Weak Price Action", "negative"),
])
def test_roundups_read_words_next_to_company(title, expected):
    assert impact_rate(title, company="Bajaj Auto")["impact"] == expected


def test_price_wording_alone_is_not_strong():
    assert impact_rate("Bajaj Auto shares rally, rally, surge")["impact"] == "positive"
