"""Settings from environment (.env for development). Secrets are never read from here in
production: provider API keys live in the OS keychain (see security.py)."""
from __future__ import annotations

import json
import os
import secrets
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parent.parent / ".env")


@dataclass
class Settings:
    provider: str = ""
    api_token: str = ""
    db_path: str = str(Path.home() / ".market-terminal" / "cache.sqlite3")
    host: str = "127.0.0.1"
    port: int = 8765
    news_feeds_file: str = ""
    allowed_origins: list[str] = field(default_factory=list)
    token_was_generated: bool = False


def load_settings() -> Settings:
    token = os.getenv("MIT_API_TOKEN", "")
    generated = False
    if not token:
        token = secrets.token_urlsafe(32)
        generated = True
    origins = os.getenv("MIT_ALLOWED_ORIGINS",
                        "http://localhost:5173,http://127.0.0.1:5173,tauri://localhost,http://tauri.localhost")
    return Settings(
        provider=os.getenv("MIT_PROVIDER", ""),  # empty → use the choice saved in the app
        api_token=token,
        db_path=os.getenv("MIT_DB_PATH", Settings.db_path),
        host=os.getenv("MIT_HOST", "127.0.0.1"),
        port=int(os.getenv("MIT_PORT", "8765")),
        news_feeds_file=os.getenv("MIT_NEWS_FEEDS", str(Path(__file__).parent / "data" / "news_feeds.json")),
        allowed_origins=[o.strip() for o in origins.split(",") if o.strip()],
        token_was_generated=generated,
    )


def load_news_feeds(path: str) -> list[dict]:
    try:
        feeds = json.loads(Path(path).read_text()).get("feeds", [])
    except FileNotFoundError:
        return []
    # Only feeds the user explicitly marked as authorised are used.
    return [f for f in feeds if f.get("authorized") is True and f.get("url")]
