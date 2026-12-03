# Fundamentals import format

The app never estimates or scrapes financials. You import a JSON file built from your licensed
vendor's data (Settings → Import fundamentals, or `python -m app.cli import-fundamentals file.json`).
See `backend/tests/fixtures/democo.json` for a complete, **fictional** example.

```jsonc
{
  "symbol": "INFY",                        // must exist in the universe
  "company_name": "Infosys Ltd",
  "sector": "Information Technology",
  "sector_type": "industrial",             // industrial | bank | nbfc | insurance  (selects the rule set)
  "unit": "INR crore",                     // unit for all absolute amounts
  "business": { "description": "...", "segments": [], "markets": [], "advantages": [], "risks": [] },
  "annual": [                              // oldest → newest; ≥3 rows with revenue, net_profit, equity to get a score
    { "period": "FY2025", "period_end": "2025-03-31", "source": "ar2025",
      "revenue": 0, "ebitda": 0, "ebit": 0, "net_profit": 0, "interest": 0,
      "total_debt": 0, "cash": 0, "equity": 0, "cfo": 0, "capex": 0,
      "eps": 0, "dps": 0, "receivables": 0, "inventory": 0, "payables": 0,
      // financials only:
      "gnpa_pct": null, "nnpa_pct": null, "car_pct": null, "nim_pct": null, "roa_pct": null }
  ],
  "quarterly": [],                          // same fields, optional (shown, not yet scored)
  "valuation": { "as_of": "2025-11-28", "price": 0, "pe": 0, "pb": 0, "ev_ebitda": 0,
                 "pe_5y_median": 0, "sector_pe_median": 0, "dividend_yield_pct": 0 },
  "shareholding": [ { "period": "2025-09", "promoter_pct": 0, "pledged_pct_of_promoter": 0 } ],
  "peers": [ { "symbol": "TCS", "roe": 0, "pe": 0 } ],
  "governance_notes": [ { "text": "...", "source": "..." } ],
  "sources": [ { "id": "ar2025", "title": "Annual report FY2025", "date": "2025-06-30", "url": "https://..." } ]
}
```

Rules enforced at import: every annual row must reference a `sources[].id`, every source needs
`id`, `title` and `date`, and `sector_type` must be one of the four values. Missing numbers should
be `null` or omitted. They show as "n/a" and lower the score's confidence; they are never filled in.

Formulas: see `backend/app/fundamentals/metrics.py` (ROE = PAT / average equity; ROCE = EBIT /
average (equity + debt); FCF = CFO − |capex|; receivable days = receivables / revenue × 365; etc.).
Score thresholds: `backend/app/fundamentals/scoring.py`. Strategy rules: `strategies.py`.
