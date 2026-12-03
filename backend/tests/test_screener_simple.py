"""Screener export importer (synthetic workbook in the documented Data Sheet layout) + plain report card."""
import io
import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from openpyxl import Workbook

os.environ.setdefault("MIT_API_TOKEN", "test-token")
os.environ.setdefault("MIT_PROVIDER", "demo")
os.environ.setdefault("MIT_DB_PATH", ":memory:")
os.environ.setdefault("MIT_AUTO_FUNDAMENTALS", "0")
os.environ.setdefault("MIT_NSE_FEED", "0")
os.environ.setdefault("MIT_NEWS_POLL", "0")
os.environ.setdefault("MIT_SCREENER_WATCH", "0")

from app.fundamentals import screener_export, simple  # noqa: E402
from app.fundamentals.service import build, validate  # noqa: E402

YEARS = [datetime(y, 3, 31) for y in range(2015, 2026)]  # 11 fiscal years
QTRS = [datetime(2024, 12, 31), datetime(2025, 3, 31), datetime(2025, 6, 30), datetime(2025, 9, 30)]


def make_export(company="Tata Consultancy Services Ltd") -> bytes:
    wb = Workbook()
    wb.active.title = "Profit & Loss"
    ws = wb.create_sheet("Data Sheet")
    n = len(YEARS)
    sales = [1000 * 1.12 ** i for i in range(n)]
    rows = [
        ["COMPANY NAME", company], [],
        ["META"], ["Number of shares", 3.6e9], ["Face Value", 1], ["Current Price", 3200], ["Market Capitalization", 1152000], [],
        ["PROFIT & LOSS"], ["Report Date", *YEARS], ["Sales", *sales],
        ["Other Income", *[20] * n], ["Depreciation", *[s * 0.03 for s in sales]], ["Interest", *[5] * n],
        ["Profit before tax", *[s * 0.26 for s in sales]], ["Tax", *[s * 0.066 for s in sales]],
        ["Net profit", *[s * 0.194 for s in sales]], ["Dividend Amount", *[s * 0.1 for s in sales]], [],
        ["Quarters"], ["Report Date", *QTRS], ["Sales", 300, 310, 320, 330], ["Net profit", 58, 60, 62, 64], [],
        ["BALANCE SHEET"], ["Report Date", *YEARS], ["Equity Share Capital", *[360] * n],
        ["Reserves", *[500 + 120 * i for i in range(n)]], ["Borrowings", *[50] * n], ["Other Liabilities", *[200] * n],
        ["Net Block", *[300 + 20 * i for i in range(n)]], ["Capital Work in Progress", *[10] * n],
        ["Receivables", *[s * 0.2 for s in sales]], ["Inventory", *[0] * n], ["Cash & Bank", *[150] * n],
        ["No. of Equity Shares", *[3.6e9] * n], [],
        ["CASH FLOW:"], ["Report Date", *YEARS], ["Cash from Operating Activity", *[s * 0.2 for s in sales]], [],
        ["PRICE:", *[800 + 220 * i for i in range(n)]], [],
        ["DERIVED:"], ["Adjusted Equity Shares in Cr", *[360] * n],
    ]
    for r in rows:
        ws.append(r)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_reads_ten_plus_years_and_derives_figures():
    sheet = screener_export.read_data_sheet(make_export())
    assert sheet["company"] == "Tata Consultancy Services Ltd" and len(sheet["pl"]["revenue"]) == 11
    p = screener_export.build_payload(sheet, "TCS", "Tata Consultancy Services", "Information Technology", "industrial", "2026-12-01")
    assert not validate(p) and len(p["annual"]) == 11 and p["unit"] == "INR crore"
    last = p["annual"][-1]
    assert last["period"] == "FY2025" and last["equity"] == pytest.approx(360 + 500 + 1200)
    assert last["ebit"] == pytest.approx(last["revenue"] * 0.26 + 5)
    assert last["eps"] == pytest.approx(last["net_profit"] * 1e7 / 3.6e9)
    assert last["capex"] == pytest.approx(20 + last["revenue"] * 0.03)  # Δ(net block + CWIP) + depreciation
    v = p["valuation"]
    assert v["pe"] == pytest.approx(3200 * 3.6e9 / (244 * 1e7)) and v["pe_5y_median"] and v["pe_history_points"] == 5
    rep = build(p, "now")
    coffee = next(s for s in rep["strategies"] if s["name"] == "Coffee Can")
    assert not any("10 years" in m["rule"] for m in coffee["missing"])  # 11 years → 10-year rule evaluable


def test_rejects_non_screener_workbook():
    wb = Workbook()
    buf = io.BytesIO()
    wb.save(buf)
    with pytest.raises(ValueError, match="Data Sheet"):
        screener_export.read_data_sheet(buf.getvalue())


def test_api_import_and_downloads_watcher(tmp_path):
    from fastapi.testclient import TestClient
    from app import routes_analytics as ra
    from app.main import app
    H = {"Authorization": "Bearer test-token"}
    with TestClient(app) as c:
        r = c.post("/api/fundamentals/TCS/screener", headers={**H, "X-Filename": "tcs.xlsx"}, content=make_export())
        assert r.status_code == 200 and len(r.json()["years"]) == 11
        assert c.post("/api/fundamentals/INFY/screener", headers=H, content=make_export()).status_code == 409  # file is TCS
        rep = c.get("/api/fundamentals/TCS", headers=H).json()
        assert rep["import_source"] == "screener-export" and len(rep["metric_table"]["periods"]) == 11
        assert rep["simple"]["cards"] and rep["simple"]["business"] in ("good", "ok", "bad")
        # watcher: an export saved to the watched folder is imported automatically
        (tmp_path / "Infosys.xlsx").write_bytes(make_export("Infosys Ltd"))
        (tmp_path / "budget.xlsx").write_bytes(b"not really a workbook")
        ra.DOWNLOADS = tmp_path
        ra.S.store.set_setting("screener_watch", None)
        st = ra.scan_downloads()
        assert any(e.get("symbol") == "INFY" and e["result"] == "imported" for e in st["events"])
        assert ra.scan_downloads()["events"] == st["events"]  # same file not imported twice


def test_report_card_plain_language():
    fx = json.loads((Path(__file__).parent / "fixtures" / "democo.json").read_text())
    s = build(fx, "now")["simple"]
    keys = [c["key"] for c in s["cards"]]
    assert keys == ["growth", "profit", "efficiency", "safety", "cash", "consistency", "ownership", "dividends", "price"]
    assert s["price"] == "bad" and s["business"] in ("good", "ok")       # good business can still be expensive
    assert 0 <= s["overall"] <= 10 and all(a["rating"] is None or 0 <= a["rating"] <= 10 for a in s["areas"])
    assert all(a["light"] == simple.light(a["rating"]) for a in s["areas"])  # light always matches the rating
    own = next(a for a in s["areas"] if a["key"] == "ownership")
    assert own["rating"] is not None and "girvi" in own["text_hi"]            # fixture has a pledge
    assert len(s["trend"]) == 10 and s["key_numbers"]["years"] == 10
    assert all("%" not in c["text_hi"] or c["key"] in ("growth", "ownership") for c in s["cards"])  # minimal jargon
    assert "Munafa badh raha hai, par cash kam aa raha hai." in s["warnings_hi"]


def test_report_card_bank_and_missing_data():
    out = simple.report_card({"latest": {}, "rev_cagr_3y": None, "roe_avg5": 16, "roa_avg5": 1.8}, {}, "bank", [], [])
    keys = {c["key"]: c["light"] for c in out["cards"]}
    assert "cash" not in keys and keys["safety"] == "unknown" and keys["profit"] == "good" and keys["consistency"] == "unknown"
    assert out["price"] == "unknown" and out["overall"] is None  # fewer than 3 rated business areas → no overall
