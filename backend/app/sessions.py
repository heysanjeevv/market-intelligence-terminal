"""NSE session calendar (timezone-aware, Asia/Kolkata).

Holidays are loaded from data/nse_holidays.json. That file ships EMPTY on purpose: populate it from
the official NSE holiday circular for the year. Until then, every weekday is treated as a session
and the status endpoint reports `holidays_loaded: false`.
"""
from __future__ import annotations

import json
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

IST = ZoneInfo("Asia/Kolkata")
PRE_OPEN = time(9, 0)
OPEN = time(9, 15)
CLOSE = time(15, 30)
SESSION_MINUTES = 375

_HOLIDAY_FILE = Path(__file__).parent / "data" / "nse_holidays.json"


def _load_holidays() -> set[date]:
    try:
        raw = json.loads(_HOLIDAY_FILE.read_text())
        return {date.fromisoformat(d) for d in raw.get("holidays", [])}
    except FileNotFoundError:
        return set()


HOLIDAYS = _load_holidays()


def is_session_day(d: date) -> bool:
    return d.weekday() < 5 and d not in HOLIDAYS


def session_status(now: datetime | None = None) -> dict:
    now = (now or datetime.now(IST)).astimezone(IST)
    d, t = now.date(), now.time()
    if not is_session_day(d):
        state = "closed (holiday/weekend)"
    elif t < PRE_OPEN:
        state = "closed (pre-market)"
    elif t < OPEN:
        state = "pre-open"
    elif t <= CLOSE:
        state = "open"
    else:
        state = "closed (post-market)"
    return {"state": state, "is_open": state == "open", "exchange_time": now.isoformat(),
            "timezone": "Asia/Kolkata", "holidays_loaded": bool(HOLIDAYS)}


def last_sessions(n: int, until: date | None = None, include_today_if_closed: bool = True) -> list[date]:
    """Most recent n completed session dates, oldest first."""
    now = datetime.now(IST)
    d = until or now.date()
    if until is None and not (include_today_if_closed and now.time() > CLOSE):
        d -= timedelta(days=1)
    out: list[date] = []
    while len(out) < n:
        if is_session_day(d):
            out.append(d)
        d -= timedelta(days=1)
    return out[::-1]


def session_open_epoch(d: date) -> int:
    return int(datetime.combine(d, OPEN, IST).timestamp())
