"""News sources: NSE official announcements feed and Google News RSS search (per company).

Both are RSS feeds published for feed readers. The app identifies itself honestly, polls NSE every
5 minutes and fetches Google News only for the stock being viewed (cached 10 minutes). Headlines
link to the original publisher/exchange document; article text is not copied.
"""
from __future__ import annotations

import calendar
import hashlib
import re
import time
from urllib.parse import quote_plus

import feedparser
import httpx

UA = {"User-Agent": "MarketTerminal/0.1 (personal RSS reader)"}
NSE_ANN = "https://nsearchives.nseindia.com/content/RSS/Online_announcements.xml"
GOOGLE = "https://news.google.com/rss/search?q={q}&hl=en-IN&gl=IN&ceid=IN:en"


def _id(url: str) -> str:
    return hashlib.sha1(url.encode()).hexdigest()[:16]


def _ts(entry) -> float | None:
    for k in ("published_parsed", "updated_parsed"):
        if entry.get(k):
            return float(calendar.timegm(entry[k]))
    return None


def _nse_ts(s: str) -> float | None:
    """NSE timestamps are Indian time (IST), e.g. '01-Dec-2026 14:08:25'."""
    from datetime import datetime
    from zoneinfo import ZoneInfo
    try:
        return datetime.strptime(s.strip(), "%d-%b-%Y %H:%M:%S").replace(tzinfo=ZoneInfo("Asia/Kolkata")).timestamp() if s else None
    except ValueError:
        return None


class NewsSources:
    def __init__(self, client: httpx.Client | None = None):
        self.client = client or httpx.Client(timeout=20, headers=UA, follow_redirects=True)
        self._google_cache: dict[str, tuple[float, list[dict]]] = {}

    def nse_announcements(self) -> list[dict]:
        r = self.client.get(NSE_ANN)
        r.raise_for_status()
        out = []
        for e in feedparser.parse(r.content).entries:
            company = (e.get("title") or "").strip()
            desc = re.sub(r"\s+", " ", e.get("summary") or e.get("description") or "").strip()
            subject = ""
            m = re.search(r"\|\s*SUBJECT:\s*(.+)$", desc)
            if m:
                subject = m.group(1).strip()
                desc = desc[:m.start()].strip()
            link = e.get("link") or ""
            if not link:
                continue
            raw_date = e.get("published") or ""
            ts = _nse_ts(raw_date) or _ts(e)
            headline = subject or desc[:120]
            out.append({"id": _id(link), "url": link, "company": company, "title": f"{headline}", "description": desc,
                        "source": "NSE announcement", "source_kind": "exchange_filing", "published_ts": ts})
        return out

    def google_news(self, name: str, symbol: str, days: int = 14) -> list[dict]:
        key = f"{symbol}|{days}"
        hit = self._google_cache.get(key)
        if hit and time.time() - hit[0] < 600:
            return hit[1]
        q = quote_plus(f'"{name}" when:{days}d')
        r = self.client.get(GOOGLE.format(q=q))
        r.raise_for_status()
        out = []
        short = re.sub(r"\b(limited|ltd|india|industries|company|corporation|services)\b\.?", "", name.lower()).strip()
        for e in feedparser.parse(r.content).entries:
            title = (e.get("title") or "").strip()
            src = (e.get("source") or {}).get("title") if isinstance(e.get("source"), dict) else None
            if " - " in title:
                head, _, tail = title.rpartition(" - ")
                src = src or tail.strip()
                title = head.strip()
            low = title.lower()
            if short and short not in low and symbol.lower() not in low:
                continue  # keep headlines actually about this company
            link = e.get("link") or ""
            if not link:
                continue
            out.append({"id": _id(link), "url": link, "company": name, "title": title, "description": "",
                        "source": src or "News", "source_kind": "news", "published_ts": _ts(e)})
        self._google_cache[key] = (time.time(), out)
        return out
