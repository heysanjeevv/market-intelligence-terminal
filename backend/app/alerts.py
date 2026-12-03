"""Alerts: price levels, big daily moves, strong news, new official results.

Rules are stored in settings ("alerts"); fired events in "alert_events". Price/move rules are checked
on every quote published by the hub (cheap, in-process). News rules are checked by a background loop;
results rules fire when the NSE filings watcher imports a new filing. Delivery goes through `SINKS`
(the desktop app registers a macOS notification sink; the ticker gets an in-app notice).
"""
from __future__ import annotations

import time
import uuid
from typing import Callable

KINDS = {
    "price_above": "Price goes above",
    "price_below": "Price goes below",
    "move_pct": "Moves more than ±% today",
    "news_strong": "Strongly positive / negative news",
    "results": "New official results filed",
}
SINKS: list[Callable[[dict], None]] = []  # each receives a fired event dict


class Alerts:
    def __init__(self, store):
        self.store = store
        self._cache: list[dict] | None = None

    # ---- rules ----
    def rules(self) -> list[dict]:
        if self._cache is None:
            self._cache = self.store.get_setting("alerts") or []
        return self._cache

    def _save(self, rules: list[dict]) -> None:
        self._cache = rules
        self.store.set_setting("alerts", rules)

    def add(self, symbol: str, kind: str, value: float | None = None, repeat: bool = False) -> dict:
        if kind not in KINDS:
            raise ValueError(f"unknown alert kind {kind}")
        if kind in ("price_above", "price_below", "move_pct") and (value is None or value <= 0):
            raise ValueError("this alert needs a positive value")
        rule = {"id": uuid.uuid4().hex[:10], "symbol": symbol, "kind": kind, "value": value, "repeat": repeat,
                "active": True, "created": time.time(), "last_fired": None, "fired_day": None}
        self._save(self.rules() + [rule])
        return rule

    def remove(self, rule_id: str) -> None:
        self._save([r for r in self.rules() if r["id"] != rule_id])

    def events(self) -> list[dict]:
        return self.store.get_setting("alert_events") or []

    # ---- firing ----
    def _fire(self, rule: dict, title: str, message: str, extra: dict | None = None) -> dict:
        now = time.time()
        ev = {"id": uuid.uuid4().hex[:10], "rule_id": rule["id"], "symbol": rule["symbol"], "kind": rule["kind"],
              "title": title, "message": message, "time": now, **(extra or {})}
        rule["last_fired"] = now
        rule["fired_day"] = time.strftime("%Y-%m-%d")
        if not rule.get("repeat") and rule["kind"] in ("price_above", "price_below"):
            rule["active"] = False  # one-shot by default
        self._save(self.rules())
        self.store.set_setting("alert_events", ([ev] + self.events())[:100])
        for sink in SINKS:
            try:
                sink(ev)
            except Exception:
                pass
        return ev

    def check_quotes(self, quotes: dict) -> list[dict]:
        """Called with each batch of new quotes {symbol: Quote}."""
        fired = []
        today = time.strftime("%Y-%m-%d")
        for rule in self.rules():
            if not rule["active"] or rule["symbol"] not in quotes:
                continue
            q = quotes[rule["symbol"]]
            k, v = rule["kind"], rule.get("value")
            if k == "price_above" and q.ltp >= v:
                fired.append(self._fire(rule, f"{q.symbol} above {v:,.2f}", f"{q.symbol} is at ₹{q.ltp:,.2f} ({q.change_pct:+.2f}% today)"))
            elif k == "price_below" and q.ltp <= v:
                fired.append(self._fire(rule, f"{q.symbol} below {v:,.2f}", f"{q.symbol} is at ₹{q.ltp:,.2f} ({q.change_pct:+.2f}% today)"))
            elif k == "move_pct" and abs(q.change_pct) >= v and rule.get("fired_day") != today:
                word = "up" if q.change_pct > 0 else "down"
                fired.append(self._fire(rule, f"{q.symbol} {word} {abs(q.change_pct):.1f}% today",
                                        f"{q.symbol} is at ₹{q.ltp:,.2f}, {word} {abs(q.change_pct):.2f}% today (your limit ±{v:g}%)"))
        return fired

    def check_news(self, symbol: str, items: list[dict]) -> list[dict]:
        """Fire for strongly positive/negative items newer than the rule's last check."""
        fired = []
        for rule in self.rules():
            if not rule["active"] or rule["kind"] != "news_strong" or rule["symbol"] != symbol:
                continue
            since = rule["created"]
            seen = set(rule.get("seen", []))
            for it in items:
                key = it.get("id") or it.get("url") or it["title"]
                if (it.get("impact") in ("strong positive", "strong negative") and (it.get("published_ts") or 0) > since
                        and key not in seen):
                    rule["seen"] = (list(seen) + [key])[-200:]  # never notify twice for the same story
                    fired.append(self._fire(rule, f"{symbol}: {it['impact']} news", it["title"][:180],
                                            {"url": it.get("url"), "impact": it["impact"]}))
                    break  # one notification per check is enough
        return fired

    def check_results(self, symbol: str, summary: str, url: str | None = None) -> list[dict]:
        fired = []
        for rule in self.rules():
            if rule["active"] and rule["kind"] == "results" and rule["symbol"] == symbol:
                fired.append(self._fire(rule, f"{symbol}: new results filed", summary, {"url": url}))
        return fired
