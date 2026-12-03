"""Yahoo fundamentals adapter (mocked HTTP) + valuation roll-forward."""
import numpy as np
import httpx
import pytest

from app.fundamentals.service import build as build_report, validate
from app.fundamentals.yahoo_fund import YahooFundamentals, sector_type
from app.providers.base import Candles


def ts_payload(currency: str, banks: bool = False):
    years = ["2023-03-31", "2024-03-31", "2025-03-31", "2026-03-31"]
    def s(name, vals, cur=currency):
        return {"meta": {"type": [name]}, name: [{"asOfDate": d, "currencyCode": cur, "reportedValue": {"raw": v}} for d, v in zip(years, vals)]}
    cr = 1e7 if currency == "INR" else 1e6
    res = [
        s("annualTotalRevenue", [1000 * cr, 1100 * cr, 1250 * cr, 1400 * cr]),
        s("annualNetIncome", [100 * cr, 120 * cr, 140 * cr, 160 * cr]),
        s("annualEBITDA", [200 * cr, 220 * cr, 250 * cr, 280 * cr]),
        s("annualEBIT", [150 * cr, 170 * cr, 190 * cr, 210 * cr]),
        s("annualStockholdersEquity", [800 * cr, 880 * cr, 960 * cr, 1050 * cr]),
        s("annualTotalDebt", [100 * cr, 90 * cr, 80 * cr, 70 * cr]),
        s("annualOperatingCashFlow", [110 * cr, 130 * cr, 150 * cr, 170 * cr]),
        s("annualCapitalExpenditure", [-40 * cr, -45 * cr, -50 * cr, -55 * cr]),
        s("annualCashDividendsPaid", [-30 * cr, -35 * cr, -40 * cr, -50 * cr]),
        s("annualOrdinarySharesNumber", [1e9, 1e9, 1e9, 1e9], cur=None),
        s("annualDilutedEPS", [10, 12, 14, 16]),
        s("annualTotalAssets", [5000 * cr] * 4),
        {"meta": {"type": ["trailingPeRatio"]}, "trailingPeRatio": [
            {"asOfDate": d, "reportedValue": {"raw": v}} for d, v in [("2023-06-30", 30), ("2024-06-30", 28), ("2025-06-30", 26), ("2026-11-20", 20)]]},
        {"meta": {"type": ["trailingMarketCap"]}, "trailingMarketCap": [{"asOfDate": "2026-11-20", "currencyCode": "INR", "reportedValue": {"raw": 5000 * 1e7}}]},
        {"meta": {"type": ["annualInventory"]}, "annualInventory": []},
    ]
    return {"timeseries": {"result": res}}


def make(currency="INR", peer_pe=22.0):
    def h(req: httpx.Request):
        sym = req.url.path.rsplit("/", 1)[-1]
        if req.url.params["type"] == "trailingPeRatio":  # peer lookup
            return httpx.Response(200, json={"timeseries": {"result": [{"meta": {"type": ["trailingPeRatio"]}, "trailingPeRatio": [
                {"asOfDate": "2026-11-20", "reportedValue": {"raw": peer_pe + (1 if sym.startswith("B") else 0)}}]}]}})
        return httpx.Response(200, json=ts_payload(currency))
    return YahooFundamentals(client=httpx.Client(transport=httpx.MockTransport(h)))


def test_inr_company_scaled_to_crore_and_valid():
    p = make().build("TITAN", "Titan", "Consumer Durables", peers=["ASIANPAINT", "BXX"])
    assert p["unit"] == "INR crore" and p["reporting_currency"] == "INR" and not validate(p)
    a = p["annual"][-1]
    assert a["period"] == "FY2026" and a["revenue"] == pytest.approx(1400) and a["capex"] == pytest.approx(55)  # capex made positive
    assert a["eps"] == 16 and a["dps"] == pytest.approx(50 * 1e7 / 1e9)  # per-share values not scaled
    v = p["valuation"]
    assert v["pe"] == 20 and v["pe_5y_median"] == pytest.approx(27) and v["pe_history_points"] == 4
    assert v["sector_pe_median"] == pytest.approx(22)  # median of peers 22, 23 and own 20
    assert v["dividend_yield_pct"] == pytest.approx(50 / 5000 * 100)
    assert p["business"]["description"] is None and any("description" in g for g in p["data_gaps"])


def test_usd_reporter_kept_in_usd_and_no_mixed_currency_yield():
    p = make("USD").build("INFY", "Infosys", "Information Technology")
    assert p["unit"] == "USD million" and p["annual"][-1]["revenue"] == pytest.approx(1400)
    assert p["valuation"]["dividend_yield_pct"] is None  # USD dividends vs INR market cap: not computed


def test_bank_gets_roa_and_gap_notice():
    assert sector_type("HDFCBANK") == "bank" and sector_type("BAJFINANCE") == "nbfc" and sector_type("TCS") == "industrial"
    p = make().build("HDFCBANK", "HDFC Bank", "Financial Services")
    assert p["sector_type"] == "bank" and p["annual"][-1]["roa_pct"] == pytest.approx(160 / 5000 * 100)
    assert any("GNPA" in g for g in p["data_gaps"])


def test_report_builds_from_auto_payload():
    r = build_report(make().build("TITAN", "Titan", "Consumer Durables"), "now")
    assert r["available"] and r["score"]["score"] is not None and r["company"]["auto_source"] == "yahoo"
    assert next(s for s in r["strategies"] if s["name"] == "Coffee Can")["fit"] is None  # needs 10 years; only 4 here


def test_no_revenue_means_no_payload():
    y = YahooFundamentals(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(200, json={"timeseries": {"result": []}}))))
    assert y.build("XYZ", "X", "Y") is None


def test_valuation_roll_forward():
    from app.routes_analytics import roll_valuation_forward
    t = np.array([1795000000 + 86400 * i for i in range(10)], dtype=np.int64)
    c = np.linspace(100, 110, 10)
    daily = Candles("X", "1d", t, c, c, c, c, np.ones(10, dtype=np.int64), "yahoo", "delayed")
    from datetime import datetime, timezone
    as_of = datetime.fromtimestamp(int(t[4]), timezone.utc).date().isoformat()
    p = {"auto_source": "yahoo", "valuation": {"as_of": as_of, "pe": 20.0, "pb": 4.0, "dividend_yield_pct": 2.0}}
    out = roll_valuation_forward(p, daily)["valuation"]
    k = 110 / c[4]
    assert out["pe"] == pytest.approx(20 * k, rel=0.02) and out["dividend_yield_pct"] == pytest.approx(2 / k, rel=0.02)
    assert out["rolled_from"] == as_of
    demo = Candles("X", "1d", t, c, c, c, c, np.ones(10, dtype=np.int64), "demo", "demo")
    assert roll_valuation_forward(p, demo) is p  # never adjusted with synthetic prices
    assert roll_valuation_forward({"valuation": p["valuation"]}, daily)["valuation"]["pe"] == 20.0  # imported data untouched
