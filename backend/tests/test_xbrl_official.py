"""Official XBRL import: parser, merge rules, API. Files below are SYNTHETIC, shaped like SEBI LODR filings."""
import os

import pytest

os.environ.setdefault("MIT_API_TOKEN", "test-token")
os.environ.setdefault("MIT_PROVIDER", "demo")
os.environ.setdefault("MIT_DB_PATH", ":memory:")
os.environ.setdefault("MIT_AUTO_FUNDAMENTALS", "0")
os.environ.setdefault("MIT_NSE_FEED", "0")
os.environ.setdefault("MIT_NEWS_POLL", "0")
os.environ.setdefault("MIT_SCREENER_WATCH", "0")

from app.fundamentals import official, xbrl  # noqa: E402
from app.fundamentals.service import build, validate  # noqa: E402

HEAD = '''<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance" xmlns:in-bse-fin="http://www.bseindia.com/xbrl/fin/2020-03-31/in-bse-fin"
  xmlns:xbrldi="http://xbrl.org/2006/xbrldi" xmlns:in-capmkt="http://www.sebi.gov.in/xbrl/2023-02-28/in-capmkt">'''


def ctx(cid, start=None, end=None, instant=None, member=None):
    seg = f'<xbrli:segment><xbrldi:explicitMember dimension="in-capmkt:CategoryAxis">{member}</xbrldi:explicitMember></xbrli:segment>' if member else ""
    per = f"<xbrli:instant>{instant}</xbrli:instant>" if instant else f"<xbrli:startDate>{start}</xbrli:startDate><xbrli:endDate>{end}</xbrli:endDate>"
    return f'<xbrli:context id="{cid}"><xbrli:entity><xbrli:identifier scheme="x">X</xbrli:identifier>{seg}</xbrli:entity><xbrli:period>{per}</xbrli:period></xbrli:context>'


def fact(name, cref, val, ns="in-bse-fin", unit="INR"):
    return f'<{ns}:{name} contextRef="{cref}" unitRef="{unit}" decimals="0">{val}</{ns}:{name}>'


def results_file(symbol="TCS", fy_end="2025-03-31", fy_start="2024-04-01", q_start="2025-01-01", nature="Consolidated", scale=1.0):
    cr = 1e7 * scale
    body = "".join([
        ctx("OneD", q_start, fy_end), ctx("FourD", fy_start, fy_end), ctx("OneI", instant=fy_end),
        ctx("SegD", fy_start, fy_end, member="in-bse-fin:SegmentOneMember"),
        f"<in-bse-fin:Symbol contextRef=\"OneD\">{symbol}</in-bse-fin:Symbol>",
        f"<in-bse-fin:NatureOfReportStandaloneConsolidated contextRef=\"OneD\">{nature}</in-bse-fin:NatureOfReportStandaloneConsolidated>",
        fact("RevenueFromOperations", "OneD", 600 * cr), fact("RevenueFromOperations", "FourD", 2400 * cr),
        fact("RevenueFromOperations", "SegD", 999 * cr),  # segment break-up: must be ignored
        fact("FinanceCosts", "FourD", 20 * cr), fact("DepreciationDepletionAndAmortisationExpense", "FourD", 80 * cr),
        fact("ProfitBeforeTax", "FourD", 500 * cr), fact("ProfitLossForPeriod", "FourD", 380 * cr), fact("ProfitLossForPeriod", "OneD", 100 * cr),
        fact("ProfitOrLossAttributableToOwnersOfParent", "FourD", 370 * cr),
        fact("DilutedEarningsLossPerShareFromContinuingAndDiscontinuedOperations", "FourD", 101.5, unit="INRPerShare"),
        fact("EquityAttributableToOwnersOfParent", "OneI", 1500 * cr), fact("BorrowingsNoncurrent", "OneI", 60 * cr),
        fact("BorrowingsCurrent", "OneI", 40 * cr), fact("CashAndCashEquivalents", "OneI", 300 * cr),
        fact("TradeReceivablesCurrent", "OneI", 450 * cr), fact("Assets", "OneI", 2500 * cr),
        fact("CashFlowsFromUsedInOperatingActivities", "FourD", 420 * cr),
        fact("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", "FourD", -90 * cr),
        fact("DividendsPaidClassifiedAsFinancingActivities", "FourD", -150 * cr),
        fact("SomeUnknownElement", "FourD", 12345),
    ])
    return (HEAD + body + "</xbrli:xbrl>").encode()


def shareholding_file(symbol="TCS", date="2025-03-31"):
    m = "in-capmkt:ShareholdingOfPromoterAndPromoterGroupMember"
    body = "".join([
        ctx("P", instant=date, member=m), ctx("Pub", instant=date, member="in-capmkt:PublicShareholdingMember"),
        f"<in-capmkt:Symbol contextRef=\"P\">{symbol}</in-capmkt:Symbol>",
        fact("ShareholdingAsAPercentageOfTotalNumberOfShares", "P", 72.3, ns="in-capmkt", unit="pure"),
        fact("NumberOfSharesPledgedOrOtherwiseEncumberedAsAPercentageOfTotalNumberOfSharesHeld", "P", 1.5, ns="in-capmkt", unit="pure"),
        fact("ShareholdingAsAPercentageOfTotalNumberOfShares", "Pub", 27.7, ns="in-capmkt", unit="pure"),
    ])
    return (HEAD + body + "</xbrli:xbrl>").encode()


def test_parse_results_periods_and_values():
    r = xbrl.parse(results_file())
    assert r["company"]["symbol"] == "TCS" and r["company"]["consolidated"] is True
    fy = next(p for p in r["periods"] if p["months"] == 12)
    q = next(p for p in r["periods"] if p["months"] == 3)
    assert fy["period_end"] == "2025-03-31" and fy["revenue"] == pytest.approx(2400)  # segment 999 ignored
    assert fy["net_profit"] == pytest.approx(370)          # owners-of-parent preferred over total PAT
    assert fy["ebit"] == pytest.approx(520) and fy["ebitda"] == pytest.approx(600)  # PBT + finance cost (+ D&A)
    assert fy["eps"] == pytest.approx(101.5) and fy["interest"] == pytest.approx(20)
    assert fy["total_debt"] == pytest.approx(100) and fy["equity"] == pytest.approx(1500) and fy["cash"] == pytest.approx(300)
    assert fy["cfo"] == pytest.approx(420) and fy["capex"] == pytest.approx(90) and fy["dividends_paid"] == pytest.approx(150)
    assert q["revenue"] == pytest.approx(600) and q["net_profit"] == pytest.approx(100)
    assert r["unmatched_numeric_elements"] == 1


def test_parse_shareholding():
    r = xbrl.parse(shareholding_file())
    assert r["shareholding"] == [{"period": "2025-03-31", "promoter_pct": 72.3, "pledged_pct": 1.5}]


def test_rejects_non_xbrl_and_entity_attacks():
    with pytest.raises(ValueError):
        xbrl.parse(b"<html><body>nope</body></html>")
    bomb = b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa"><!ENTITY b "&a;&a;&a;&a;">]><xbrl>&b;</xbrl>'
    with pytest.raises(Exception):
        xbrl.parse(bomb)


def test_merge_builds_history_and_overrides_auto():
    store = official.empty()
    for y in range(2015, 2026):  # eleven official years = ten years of growth
        store, _ = official.add_filing(store, xbrl.parse(results_file(fy_end=f"{y}-03-31", fy_start=f"{y-1}-04-01", q_start=f"{y}-01-01",
                                                                      scale=1 + 0.12 * (y - 2016))), f"tcs_fy{y}.xml")
    store, _ = official.add_filing(store, xbrl.parse(shareholding_file()), "tcs_shp.xml")
    auto = {"symbol": "TCS", "company_name": "TCS", "sector": "IT", "sector_type": "industrial", "unit": "USD million", "auto_source": "yahoo",
            "annual": [{"period": "FY2025", "period_end": "2025-03-31", "source": "yahoo-ts", "revenue": 1.0}], "quarterly": [],
            "valuation": {"pe": 25, "pe_5y_median": 28}, "sources": [{"id": "yahoo-ts", "title": "y", "date": "2026-01-01"}],
            "data_gaps": ["promoter pledge & shareholding pattern", "history beyond ~4 fiscal years"]}
    p = official.apply(auto, store, "TCS", "TCS", "IT", "industrial")
    assert p["unit"] == "INR crore" and len(p["annual"]) == 11 and p["annual"][-1]["revenue"] > 1000  # USD rows dropped, not mixed
    assert p["valuation"]["pe"] == 25                     # currency-free ratios kept
    assert p["shareholding"][-1]["pledged_pct_of_promoter"] == 1.5
    assert p["annual"][-1]["dps"] > 0 and not p["data_gaps"]
    assert not validate(p)
    rep = build(p, "now")
    coffee = next(s for s in rep["strategies"] if s["name"] == "Coffee Can")
    assert not any("10 years" in m["rule"] for m in coffee["missing"])  # 10-year rule now evaluable
    assert any(f["title"] == "Promoter shares pledged" for f in rep["red_flags"])


def test_standalone_never_overwrites_consolidated():
    store, _ = official.add_filing(official.empty(), xbrl.parse(results_file()), "c.xml")
    store, _ = official.add_filing(store, xbrl.parse(results_file(nature="Standalone", scale=0.5)), "s.xml")
    assert store["rows"]["2025-03-31|12"]["revenue"] == pytest.approx(2400)


def test_api_import_flow():
    from fastapi.testclient import TestClient
    from app.main import app
    H = {"Authorization": "Bearer test-token"}
    with TestClient(app) as c:
        c.delete("/api/fundamentals/TCS/official", headers=H)
        assert c.get("/api/fundamentals/TCS", headers=H).json()["available"] is False
        r = c.post("/api/fundamentals/TCS/xbrl", headers={**H, "X-Filename": "tcs.xml"}, content=results_file())
        assert r.status_code == 200 and r.json()["periods_added"]
        assert c.post("/api/fundamentals/INFY/xbrl", headers=H, content=results_file("TCS")).status_code == 409  # wrong company
        assert c.post("/api/fundamentals/TCS/xbrl", headers=H, content=b"not xml").status_code == 422
        assert c.put("/api/fundamentals/TCS/description", headers=H, json={"text": "IT services company.", "source": "AR FY2025"}).status_code == 200
        rep = c.get("/api/fundamentals/TCS", headers=H).json()
        assert rep["available"] and rep["company"]["unit"] == "INR crore" and rep["official"]["filings"] == 1
        assert rep["company"]["business"]["description"] == "IT services company."
        assert c.post("/api/fundamentals/TCS/xbrl", content=results_file()).status_code == 401
        c.delete("/api/fundamentals/TCS/official", headers=H)


# ---------------- NSE feed watcher (mocked HTTP)
import httpx  # noqa: E402

from app.fundamentals.nse_feed import NseFeedWatcher, match_company, parse_feed  # noqa: E402

FEED = b"""<?xml version="1.0"?><rss version="2.0"><channel><title>NSE</title>
<item><title>Tata Consultancy Services Limited</title><link>https://nsearchives.nseindia.com/corporate/xbrl/INTEGRATED_FILING_INDAS_1_WEB.xml</link>
<description>Integrated Filing- Financials|Original| |</description><pubDate>30-Nov-2026 22:15:08</pubDate></item>
<item><title>Tata Steel Long Products Limited</title><link>https://nsearchives.nseindia.com/corporate/xbrl/INTEGRATED_FILING_INDAS_2_WEB.xml</link>
<description>Integrated Filing- Financials|Original| |</description><pubDate>30-Nov-2026 21:00:00</pubDate></item>
<item><title>Some Unlisted Co Limited</title><link>https://nsearchives.nseindia.com/corporate/xbrl/INTEGRATED_FILING_INDAS_3_WEB.xml</link>
<description>x</description><pubDate>30-Nov-2026 20:00:00</pubDate></item>
</channel></rss>"""


def test_feed_parse_and_name_matching():
    items = parse_feed(FEED)
    assert len(items) == 3 and items[0]["link"].endswith("_1_WEB.xml") and items[0]["ts"]
    names = {"TCS": "Tata Consultancy Services", "TATASTEEL": "Tata Steel", "M&M": "Mahindra & Mahindra"}
    assert match_company("Tata Consultancy Services Limited", names) == "TCS"
    assert match_company("Mahindra &amp; Mahindra Limited", names) == "M&M"
    assert match_company("Some Unlisted Co Limited", names) is None


def test_watcher_refuses_non_filing_links():
    w = NseFeedWatcher(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, content=b"x"))), pause=0)
    with pytest.raises(ValueError):
        w.download("https://evil.example.com/x.xml")


def test_poll_imports_only_matching_company(monkeypatch):
    from fastapi.testclient import TestClient
    from app import routes_analytics as ra
    from app.main import app

    def handler(req):
        u = str(req.url)
        if u.endswith("Integrated_Filing_Financials.xml"):
            return httpx.Response(200, content=FEED)
        if u.endswith("_1_WEB.xml"):
            return httpx.Response(200, content=results_file("TCS"))
        if u.endswith("_2_WEB.xml"):  # name looks like Tata Steel, but the file says otherwise
            return httpx.Response(200, content=results_file("TATASTLLP"))
        return httpx.Response(404)
    with TestClient(app):
        app_state = ra.S
        app_state.store.set_setting("nse_feed_seen", [])
        app_state.store.set_setting("official:TCS", None)
        ra._nse_watcher = NseFeedWatcher(client=httpx.Client(transport=httpx.MockTransport(handler)), pause=0)
        st = ra.run_nse_poll()
        assert st["imported_last_poll"] == 1 and st["last_error"] is None
        results = {e["symbol"]: e["result"] for e in st["events"][:3]}
        assert results["TCS"] == "imported" and results["TATASTEEL"] == "skipped"
        store = app_state.store.get_setting("official:TCS")
        assert store["filings"][-1]["origin"] == "NSE feed (automatic)" and store["filings"][-1]["url"].startswith("https://nsearchives")
        assert ra.run_nse_poll()["imported_last_poll"] == 0  # already-seen links are not downloaded again
        app_state.store.set_setting("official:TCS", None)
        ra._nse_watcher = None
