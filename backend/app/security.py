"""Auth for the localhost API and OS-keychain access for provider secrets."""
from __future__ import annotations

import hmac

import keyring
from fastapi import HTTPException, Request, WebSocket

KEYCHAIN_SERVICE = "market-intelligence-terminal"


def check_token(expected: str, presented: str | None) -> bool:
    return bool(presented) and hmac.compare_digest(expected, presented)


def require_bearer(expected: str):
    async def dep(request: Request) -> None:
        auth = request.headers.get("authorization", "")
        token = auth[7:] if auth.lower().startswith("bearer ") else None
        if not check_token(expected, token):
            raise HTTPException(status_code=401, detail="missing or invalid bearer token")
    return dep


def ws_authorized(ws: WebSocket, expected: str) -> bool:
    # Browsers cannot set headers on WebSocket; accept the token via subprotocol or query param.
    proto = ws.headers.get("sec-websocket-protocol", "")
    for p in [x.strip() for x in proto.split(",")]:
        if p.startswith("token.") and check_token(expected, p[6:]):
            return True
    return check_token(expected, ws.query_params.get("token"))


def get_secret(name: str) -> str | None:
    """Read a provider secret (e.g. 'kite_api_key') from macOS Keychain / Windows Credential Manager."""
    try:
        return keyring.get_password(KEYCHAIN_SERVICE, name)
    except keyring.errors.KeyringError:
        return None


def set_secret(name: str, value: str) -> None:
    keyring.set_password(KEYCHAIN_SERVICE, name, value)
