"""Default instrument universe.

The Nifty 50 list below is a SNAPSHOT bundled for convenience and is NOT authoritative.
Index constituents change semi-annually. Use `import_constituents_csv()` with the official
`ind_nifty50list.csv` published by NSE Indices Ltd to verify/update it.
"""
from __future__ import annotations

import csv
import io
from dataclasses import dataclass, asdict

NIFTY50_SNAPSHOT_AS_OF = "2025-10 (unverified snapshot)"

# (symbol, company name, sector)
NIFTY50_SNAPSHOT: list[tuple[str, str, str]] = [
    ("ADANIENT", "Adani Enterprises", "Metals & Mining"),
    ("ADANIPORTS", "Adani Ports and SEZ", "Services"),
    ("APOLLOHOSP", "Apollo Hospitals", "Healthcare"),
    ("ASIANPAINT", "Asian Paints", "Consumer Durables"),
    ("AXISBANK", "Axis Bank", "Financial Services"),
    ("BAJAJ-AUTO", "Bajaj Auto", "Automobile"),
    ("BAJFINANCE", "Bajaj Finance", "Financial Services"),
    ("BAJAJFINSV", "Bajaj Finserv", "Financial Services"),
    ("BEL", "Bharat Electronics", "Capital Goods"),
    ("BHARTIARTL", "Bharti Airtel", "Telecommunication"),
    ("CIPLA", "Cipla", "Healthcare"),
    ("COALINDIA", "Coal India", "Oil Gas & Fuels"),
    ("DRREDDY", "Dr. Reddy's Laboratories", "Healthcare"),
    ("EICHERMOT", "Eicher Motors", "Automobile"),
    ("ETERNAL", "Eternal", "Consumer Services"),
    ("GRASIM", "Grasim Industries", "Construction Materials"),
    ("HCLTECH", "HCL Technologies", "Information Technology"),
    ("HDFCBANK", "HDFC Bank", "Financial Services"),
    ("HDFCLIFE", "HDFC Life Insurance", "Financial Services"),
    ("HINDALCO", "Hindalco Industries", "Metals & Mining"),
    ("HINDUNILVR", "Hindustan Unilever", "FMCG"),
    ("ICICIBANK", "ICICI Bank", "Financial Services"),
    ("INDIGO", "InterGlobe Aviation", "Services"),
    ("INFY", "Infosys", "Information Technology"),
    ("ITC", "ITC", "FMCG"),
    ("JIOFIN", "Jio Financial Services", "Financial Services"),
    ("JSWSTEEL", "JSW Steel", "Metals & Mining"),
    ("KOTAKBANK", "Kotak Mahindra Bank", "Financial Services"),
    ("LT", "Larsen & Toubro", "Construction"),
    ("M&M", "Mahindra & Mahindra", "Automobile"),
    ("MARUTI", "Maruti Suzuki", "Automobile"),
    ("MAXHEALTH", "Max Healthcare", "Healthcare"),
    ("NESTLEIND", "Nestle India", "FMCG"),
    ("NTPC", "NTPC", "Power"),
    ("ONGC", "Oil & Natural Gas Corp", "Oil Gas & Fuels"),
    ("POWERGRID", "Power Grid Corp", "Power"),
    ("RELIANCE", "Reliance Industries", "Oil Gas & Fuels"),
    ("SBILIFE", "SBI Life Insurance", "Financial Services"),
    ("SBIN", "State Bank of India", "Financial Services"),
    ("SHRIRAMFIN", "Shriram Finance", "Financial Services"),
    ("SUNPHARMA", "Sun Pharmaceutical", "Healthcare"),
    ("TATACONSUM", "Tata Consumer Products", "FMCG"),
    ("TMPV", "Tata Motors Passenger Vehicles", "Automobile"),
    ("TATASTEEL", "Tata Steel", "Metals & Mining"),
    ("TCS", "Tata Consultancy Services", "Information Technology"),
    ("TECHM", "Tech Mahindra", "Information Technology"),
    ("TITAN", "Titan Company", "Consumer Durables"),
    ("TRENT", "Trent", "Consumer Services"),
    ("ULTRACEMCO", "UltraTech Cement", "Construction Materials"),
    ("WIPRO", "Wipro", "Information Technology"),
]

INDICES: list[tuple[str, str, str]] = [
    ("NIFTY 50", "Nifty 50", "Broad"),
    ("NIFTY BANK", "Nifty Bank", "Sectoral"),
    ("SENSEX", "S&P BSE Sensex", "Broad"),
    ("NIFTY FIN SERVICE", "Nifty Financial Services", "Sectoral"),
    ("NIFTY IT", "Nifty IT", "Sectoral"),
    ("NIFTY AUTO", "Nifty Auto", "Sectoral"),
    ("NIFTY PHARMA", "Nifty Pharma", "Sectoral"),
    ("NIFTY FMCG", "Nifty FMCG", "Sectoral"),
    ("NIFTY METAL", "Nifty Metal", "Sectoral"),
    ("NIFTY REALTY", "Nifty Realty", "Sectoral"),
    ("NIFTY ENERGY", "Nifty Energy", "Sectoral"),
    ("NIFTY MIDCAP 100", "Nifty Midcap 100", "Broad"),
    ("NIFTY SMLCAP 100", "Nifty Smallcap 100", "Broad"),
    ("INDIA VIX", "India VIX", "Volatility"),
]

# Sector index → sector names in the snapshot (used for sector ticker modes & index views)
SECTOR_INDEX_MAP = {
    "NIFTY BANK": ["Financial Services"],
    "NIFTY FIN SERVICE": ["Financial Services"],
    "NIFTY IT": ["Information Technology"],
    "NIFTY AUTO": ["Automobile"],
    "NIFTY PHARMA": ["Healthcare"],
    "NIFTY FMCG": ["FMCG"],
    "NIFTY METAL": ["Metals & Mining"],
    "NIFTY ENERGY": ["Oil Gas & Fuels", "Power"],
}

DEMO_FICTIONAL = ("DEMOCO", "DemoCo Industries (FICTIONAL)", "Capital Goods")


@dataclass
class Instrument:
    symbol: str
    name: str
    sector: str
    kind: str  # "equity" | "index"
    exchange: str = "NSE"

    def to_dict(self) -> dict:
        return asdict(self)


def default_universe(include_demo_fictional: bool = False, nifty50: list | None = None) -> list[Instrument]:
    """`nifty50` = rows imported from the official constituent CSV; falls back to the bundled snapshot."""
    out = [Instrument(s, n, sec, "index", "BSE" if s == "SENSEX" else "NSE") for s, n, sec in INDICES]
    out += [Instrument(s, n, sec, "equity") for s, n, sec in (nifty50 or NIFTY50_SNAPSHOT)]
    if include_demo_fictional:
        s, n, sec = DEMO_FICTIONAL
        out.append(Instrument(s, n, sec, "equity", "DEMO"))
    return out


def import_constituents_csv(text: str) -> list[tuple[str, str, str]]:
    """Parse the official NSE Indices constituent CSV (columns: Company Name, Industry, Symbol, Series, ISIN Code)."""
    rows = list(csv.DictReader(io.StringIO(text)))
    if not rows or "Symbol" not in rows[0]:
        raise ValueError("Unrecognised constituent CSV: expected a 'Symbol' column")
    return [(r["Symbol"].strip(), r.get("Company Name", "").strip(), r.get("Industry", "").strip()) for r in rows]
