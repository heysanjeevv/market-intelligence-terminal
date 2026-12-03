import asyncio

import numpy as np
import pytest

from app.analytics import indicators as ind
from app.analytics.mtf import combine, label
from app.analytics.resample import resample_daily, resample_intraday
from app.analytics.smc import SmcParams, analyze, find_swings
from app.providers.base import Candles
from app.providers.demo import DemoProvider


def mk(o, h, l, c, v=None, tf="1d"):
    n = len(c)
    return Candles("TEST", tf, np.arange(n, dtype=np.int64) * 86400 + 1_700_000_000, np.array(o, float), np.array(h, float),
                   np.array(l, float), np.array(c, float), np.array(v if v is not None else [1000] * n, dtype=np.int64), "test", "demo")


# ---------------- indicators
def test_sma_ema_known_values():
    x = np.arange(1, 11, dtype=float)
    assert ind.sma(x, 3)[2] == pytest.approx(2.0)
    assert np.isnan(ind.sma(x, 3)[1])
    e = ind.ema(x, 3)
    assert e[2] == pytest.approx(2.0)          # seeded with SMA
    assert e[3] == pytest.approx(0.5 * 4 + 0.5 * 2.0)


def test_rsi_extremes():
    assert ind.rsi(np.arange(1, 40, dtype=float), 14)[-1] == pytest.approx(100.0)
    assert ind.rsi(np.arange(40, 1, -1, dtype=float), 14)[-1] == pytest.approx(0.0)


def test_indicators_are_causal():
    rng = np.random.default_rng(1)
    c = 100 + np.cumsum(rng.normal(0, 1, 300))
    h, l = c + 1, c - 1
    for f in (lambda c, h, l: ind.ema(c, 20), lambda c, h, l: ind.rsi(c, 14), lambda c, h, l: ind.atr(h, l, c, 14)):
        full = f(c, h, l)
        part = f(c[:200], h[:200], l[:200])
        np.testing.assert_allclose(full[:200], part, equal_nan=True)


# ---------------- resampling
def test_intraday_resample_is_session_anchored():
    t0 = 1_764_560_700  # 2025-12-01 09:15 IST
    n = 375
    c1 = Candles("X", "1m", t0 + 60 * np.arange(n), np.ones(n), np.ones(n) * 2, np.ones(n) * 0.5, np.ones(n), np.ones(n, dtype=np.int64), "t", "demo")
    m15 = resample_intraday(c1, 15, "15m")
    assert len(m15) == 25 and m15.t[0] == t0 and m15.v[0] == 15
    h4 = resample_intraday(c1, 240, "4h")
    assert len(h4) == 2 and h4.v.tolist() == [240, 135]       # 09:15–13:15, 13:15–15:30
    assert len(resample_daily(c1)) == 1


# ---------------- SMC
def test_swings_need_right_bars_to_confirm():
    h = np.array([1, 2, 3, 9, 3, 2, 1, 2], float)
    l = h - 0.5
    conf, dev = find_swings(h, l, 3, 3)
    assert [(s.idx, s.kind) for s in conf if s.kind == "high"] == [(3, "high")]
    assert conf[0].confirm_idx == 6
    conf2, dev2 = find_swings(h[:5], l[:5], 3, 3)
    assert not [s for s in conf2 if s.kind == "high"] and [s.idx for s in dev2 if s.kind == "high"] == [3]


def _structure_series():
    # up-swing to a high at idx 5, pullback with a bearish candle, then a large bullish displacement through the high
    c = [100, 101, 102, 103, 104, 106, 104, 103, 102, 101, 100.5, 103, 108, 112, 113, 112, 110, 109]
    o = [99.5, 100, 101, 102, 103, 104, 105.5, 104, 103, 102, 101.5, 101, 103, 108, 112, 113, 112, 110]
    h = [max(a, b) + 0.3 for a, b in zip(o, c)]
    l = [min(a, b) - 0.3 for a, b in zip(o, c)]
    return o, h, l, c


def test_bos_order_block_with_displacement():
    o, h, l, c = _structure_series()
    r = analyze(mk(o, h, l, c), SmcParams(left=2, right=2))
    bull = [e for e in r["structure_events"] if e["direction"] == "bullish"]
    assert bull and bull[0]["type"] == "BOS" and bull[0]["level"] == pytest.approx(h[5])
    obs = [z for z in r["order_blocks"] if z["direction"] == "bullish"]
    assert obs, "displacement candle body > 1 ATR should create a bullish OB"
    ob = obs[0]
    j = [i for i in range(len(c)) if mk(o, h, l, c).t[i] == ob["origin_time"]][0]
    assert c[j] < o[j], "OB candle must be bearish (last down candle before the move)"
    assert ob["bottom"] == pytest.approx(l[j]) and ob["top"] == pytest.approx(h[j])


def test_no_order_block_without_displacement():
    o, h, l, c = _structure_series()
    r = analyze(mk(o, h, l, c), SmcParams(left=2, right=2, disp_mult=50))
    assert r["structure_events"] and not r["order_blocks"]


def test_choch_after_opposite_trend():
    o, h, l, c = _structure_series()
    # extend: drop hard below the swing low formed during the pullback -> CHoCH bearish
    c2 = c + [105, 100, 96, 94, 95, 97, 96]
    o2 = o + [109, 105, 100, 96, 94, 95, 97]
    h2 = [max(a, b) + 0.3 for a, b in zip(o2, c2)]
    l2 = [min(a, b) - 0.3 for a, b in zip(o2, c2)]
    r = analyze(mk(o2, h2, l2, c2), SmcParams(left=2, right=2))
    kinds = [(e["type"], e["direction"]) for e in r["structure_events"]]
    assert ("CHoCH", "bearish") in kinds


def test_fvg_detection_and_fill():
    o = [10, 10.5, 11, 14, 14.5, 14, 13, 11]
    c = [10.5, 11, 14, 14.5, 14, 13, 11, 10.5]
    h = [10.6, 11.1, 14.1, 14.6, 14.6, 14.1, 13.1, 11.1]
    l = [9.9, 10.4, 10.9, 13.9, 13.9, 12.9, 10.9, 10.4]
    # the gap between bar1 high (11.1) and bar3 low (13.9) is later fully filled -> invalidated, so not returned as open
    from app.analytics.smc import _fvgs
    a = ind.atr(np.array(h), np.array(l), np.array(c), 14)
    zs = _fvgs(np.array(h), np.array(l), np.array(c), mk(o, h, l, c).t, a, SmcParams())
    z = [z for z in zs if z["direction"] == "bullish" and z["bottom"] == pytest.approx(11.1)][0]
    assert z["top"] == pytest.approx(13.9) and z["status"] == "invalidated"
    assert z["mitigated_time"] is not None  # touched before being fully filled


def test_liquidity_sweep():
    o = [10, 11, 12, 13, 12, 11, 10, 11, 12, 12.5, 12.4]
    c = [11, 12, 13, 12, 11, 10, 11, 12, 12.5, 12.4, 12]
    h = [11.2, 12.2, 13.5, 13.2, 12.2, 11.2, 11.2, 12.2, 12.7, 13.9, 12.5]  # bar 9 wicks above 13.5 swing high, closes back below
    l = [9.8, 10.8, 11.8, 11.8, 10.8, 9.8, 9.9, 10.8, 11.8, 12.2, 11.8]
    r = analyze(mk(o, h, l, c), SmcParams(left=2, right=2))
    sw = [s for s in r["sweeps"] if s["side"] == "buy-side"]
    assert sw and sw[0]["level"] == pytest.approx(13.5) and sw[0]["idx"] == 9


@pytest.mark.parametrize("symbol,tf", [("INFY", "1d"), ("TCS", "15m"), ("NIFTY 50", "1h")])
def test_confirmed_signals_do_not_repaint(symbol, tf):
    """Everything confirmed on a prefix of the data must appear identically when more bars arrive."""
    P = SmcParams(history=10_000)  # compare full histories, not the client-facing recent window
    full = asyncio.run(DemoProvider().candles(symbol, tf, 500))
    a = analyze(full, P)
    n = len(full)
    ekey = lambda e: (e["time"], e["type"], e["direction"], round(e["level"], 6))  # noqa: E731
    okey = lambda z: (z["origin_time"], z["formation_time"], z["direction"], round(z["top"], 6), round(z["bottom"], 6))  # noqa: E731
    fkey = lambda z: (z["formation_time"], z["direction"], round(z["top"], 6), round(z["bottom"], 6))  # noqa: E731
    all_obs = {okey(z) for z in a["order_blocks"]}
    for cut in (int(n * 0.6), int(n * 0.75), int(n * 0.9)):
        part = analyze(full.head(cut), P)
        last_t = int(full.t[cut - 1])
        assert [ekey(e) for e in part["structure_events"]] == [ekey(e) for e in a["structure_events"] if e["time"] <= last_t]
        assert {okey(z) for z in part["order_blocks"]} <= all_obs
        assert [s["time"] for s in part["swings"]] == [s["time"] for s in a["swings"] if s["confirm_time"] <= last_t]
        assert [(s["time"], s["level"]) for s in part["sweeps"]] == [(s["time"], s["level"]) for s in a["sweeps"] if s["time"] <= last_t]


# ---------------- MTF
def test_mtf_labels_and_conflict():
    assert label(0.7) == "strong bullish" and label(-0.3) == "bearish" and label(0.1) == "neutral"
    views = [{"tf": "15m", "name": "15-minute", "available": True, "score": -0.8},
             {"tf": "1h", "name": "1-hour", "available": True, "score": -0.5},
             {"tf": "1d", "name": "Daily", "available": True, "score": 0.9},
             {"tf": "1w", "name": "Weekly", "available": True, "score": 0.9}]
    r = combine(views)
    assert r["conflicted"] and "pullback" in r["explanation"] and not r["status"].startswith("strong")
    r2 = combine([dict(v, score=0.9) for v in views])
    assert r2["status"] == "strong bullish" and not r2["conflicted"]
