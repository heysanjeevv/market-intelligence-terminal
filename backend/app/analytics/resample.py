"""Session-anchored resampling (NSE session starts 09:15 IST)."""
from __future__ import annotations

from datetime import datetime

import numpy as np

from ..providers.base import Candles
from ..sessions import IST


def _agg(c: Candles, keys: np.ndarray, tf: str) -> Candles:
    if len(c) == 0:
        return c
    change = np.flatnonzero(np.diff(keys)) + 1
    starts = np.concatenate([[0], change])
    ends = np.concatenate([change, [len(keys)]])
    return Candles(
        c.symbol, tf,
        t=c.t[starts],
        o=c.o[starts],
        h=np.maximum.reduceat(c.h, starts),
        l=np.minimum.reduceat(c.l, starts),
        c=c.c[ends - 1],
        v=np.add.reduceat(c.v, starts),
        source=c.source, mode=c.mode, adjusted=c.adjusted,
    )


def resample_intraday(c1: Candles, minutes: int, tf: str) -> Candles:
    """Bucket 1-minute bars into N-minute bars anchored at each session's 09:15 open."""
    ist_offset = 19800  # +05:30
    local = c1.t + ist_offset
    day = local // 86400
    minute_of_day = (local % 86400) // 60
    bucket = (minute_of_day - 555) // minutes  # 555 = 09:15
    keys = day * 10_000 + bucket
    return _agg(c1, keys, tf)


def resample_daily(c1: Candles) -> Candles:
    keys = (c1.t + 19800) // 86400
    return _agg(c1, keys, "1d")


def resample_calendar(cd: Candles, tf: str) -> Candles:
    """Daily → weekly (ISO week) or monthly."""
    dts = [datetime.fromtimestamp(int(t), IST) for t in cd.t]
    if tf == "1w":
        keys = np.array([d.isocalendar().year * 100 + d.isocalendar().week for d in dts])
    elif tf == "1M":
        keys = np.array([d.year * 100 + d.month for d in dts])
    else:
        raise ValueError(tf)
    return _agg(cd, keys, tf)
