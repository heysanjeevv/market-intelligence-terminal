"""Available market-data providers and the credentials each needs (secrets live in the OS keychain)."""
from __future__ import annotations

from ..security import get_secret
from .base import MarketDataProvider, ProviderError

PROVIDERS = {
    "angel": {"label": "Angel One SmartAPI", "kind": "broker", "status": "working",
              "note": "Live data from your own Angel One account (personal use). Needs a SmartAPI app key and TOTP enabled.",
              "fields": None},  # filled from angel.FIELDS below
    "kite": {"label": "Zerodha Kite Connect", "kind": "broker", "status": "experimental",
             "note": "Live data from your own Kite Connect subscription. Access token expires daily.",
             "fields": [{"key": "kite_api_key", "label": "API key", "secret": True},
                        {"key": "kite_access_token", "label": "Access token (today)", "secret": True}]},
    "yahoo": {"label": "Yahoo Finance (unofficial)", "kind": "public", "status": "working",
              "note": "No key needed. Unofficial endpoint: may lag or rate-limit; personal use only. Each price shows its last-trade time.",
              "fields": []},
    "demo": {"label": "Demo (synthetic)", "kind": "demo", "status": "working",
             "note": "Seeded random prices for trying the app offline. Not real.", "fields": []},
}


def _fields(pid: str) -> list[dict]:
    if pid == "angel":
        from .angel import FIELDS
        return FIELDS
    return PROVIDERS[pid]["fields"]


def describe(active: str) -> list[dict]:
    out = []
    for pid, p in PROVIDERS.items():
        fields = _fields(pid)
        out.append({"id": pid, **{k: v for k, v in p.items() if k != "fields"}, "active": pid == active,
                    "fields": [{**f, "is_set": bool(get_secret(f["key"]))} for f in fields],
                    "configured": all(get_secret(f["key"]) for f in fields)})
    return out


def allowed_secret_keys() -> set[str]:
    return {f["key"] for pid in PROVIDERS for f in _fields(pid)}


def build(pid: str, index_symbols: set[str]) -> MarketDataProvider:
    if pid == "demo":
        from .demo import DemoProvider
        return DemoProvider(index_symbols=index_symbols)
    if pid == "yahoo":
        from .yahoo import YahooProvider
        return YahooProvider()
    if pid == "angel":
        from .angel import AngelProvider
        return AngelProvider.from_keychain()
    if pid == "kite":
        from .kite import KiteProvider
        return KiteProvider.from_keychain(index_symbols)
    raise ProviderError(f"unknown provider {pid}")
