"""Data-source settings: list providers, save credentials to the OS keychain, switch live.

Secrets are write-only over this API: they are stored in the keychain and never returned —
responses only say whether each field is set.
"""
from __future__ import annotations

import keyring
from fastapi import HTTPException
from pydantic import BaseModel

from . import routes_analytics
from .main import S, activate, app, auth, build_provider, log
from .providers.base import ProviderError
from .providers.registry import PROVIDERS, allowed_secret_keys, describe
from .security import KEYCHAIN_SERVICE, set_secret


class Credentials(BaseModel):
    fields: dict[str, str]


class Choice(BaseModel):
    id: str


@app.get("/api/provider", dependencies=[auth])
async def get_provider():
    return {"active": S.provider.name, "mode": S.provider.mode, "error": S.provider_error, "providers": describe(S.provider.name)}


@app.post("/api/provider/credentials", dependencies=[auth])
async def save_credentials(c: Credentials):
    allowed = allowed_secret_keys()
    bad = [k for k in c.fields if k not in allowed]
    if bad:
        raise HTTPException(400, f"unknown credential fields: {bad}")
    for k, v in c.fields.items():
        if v.strip():
            set_secret(k, v.strip())
    return {"ok": True, "saved": [k for k, v in c.fields.items() if v.strip()]}


@app.delete("/api/provider/credentials/{provider_id}", dependencies=[auth])
async def clear_credentials(provider_id: str):
    if provider_id not in PROVIDERS:
        raise HTTPException(404, "unknown provider")
    for f in next(p for p in describe(S.provider.name) if p["id"] == provider_id)["fields"]:
        try:
            keyring.delete_password(KEYCHAIN_SERVICE, f["key"])
        except keyring.errors.PasswordDeleteError:
            pass
    return {"ok": True}


@app.put("/api/provider", dependencies=[auth])
async def switch_provider(choice: Choice):
    if choice.id not in PROVIDERS:
        raise HTTPException(404, "unknown provider")
    try:
        prov = build_provider(choice.id)
        test = await prov.quotes(["NIFTY 50"])  # prove it works before switching
        if not test:
            raise ProviderError("connected, but no quote returned for NIFTY 50")
    except ProviderError as e:
        raise HTTPException(400, f"Could not switch to {PROVIDERS[choice.id]['label']}: {e}")
    except Exception as e:  # network/parse errors from a misconfigured source
        log.exception("provider test failed")
        raise HTTPException(400, f"Could not switch to {PROVIDERS[choice.id]['label']}: {e}")
    activate(prov)
    S.provider_error = None
    S.store.set_setting("provider", choice.id)
    routes_analytics._cache.clear()
    return {"ok": True, "active": prov.name, "mode": prov.mode}
