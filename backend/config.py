"""
PersonaGuard – Centralised Configuration
=========================================
Loads settings from .env (via python-dotenv) and exposes typed helpers.
Every secret stays server-side; nothing is sent to the frontend.
"""

import os
from pathlib import Path
from enum import Enum

try:
    from dotenv import load_dotenv
except ImportError:
    # python-dotenv may not be installed yet; fall back to os.environ only.
    load_dotenv = None

# Load .env from project root
_ENV_PATH = Path(__file__).resolve().parent.parent / ".env"
if load_dotenv and _ENV_PATH.exists():
    load_dotenv(_ENV_PATH, override=False)


class DemoMode(str, Enum):
    LIVE = "live"
    CACHED = "cached"
    HYBRID = "hybrid"
    SANDBOX = "sandbox"


def _get(key: str, default: str = "") -> str:
    return os.environ.get(key, default).strip()


def _get_bool(key: str, default: bool = False) -> bool:
    return _get(key, str(default)).lower() in ("true", "1", "yes")


def _get_int(key: str, default: int = 0) -> int:
    try:
        return int(_get(key, str(default)))
    except ValueError:
        return default


# ── Public configuration accessors ───────────────────────────────────

def get_demo_mode() -> DemoMode:
    raw = _get("DEMO_MODE", "cached").lower()
    try:
        return DemoMode(raw)
    except ValueError:
        return DemoMode.CACHED


def set_demo_mode(mode: DemoMode) -> None:
    """Runtime override (does NOT persist to .env, only for this process)."""
    os.environ["DEMO_MODE"] = mode.value


# Name search
NAME_SEARCH_PROVIDER = _get("NAME_SEARCH_PROVIDER", "brave")
BRAVE_SEARCH_API_KEY = _get("BRAVE_SEARCH_API_KEY")
SERPAPI_API_KEY = _get("SERPAPI_API_KEY")

# Breach
HIBP_API_KEY = _get("HIBP_API_KEY")

# GitHub
GITHUB_PAT = _get("GITHUB_PAT")

# AI classifier
LLM_ENABLED = _get_bool("LLM_ENABLED", False)
LLM_API_KEY = _get("LLM_API_KEY")
LLM_MODEL = _get("LLM_MODEL")

# Rate limits
SCAN_RATE_LIMIT_PER_HOUR = _get_int("SCAN_RATE_LIMIT_PER_HOUR", 10)

# Connector timeouts
CONNECTOR_TIMEOUT = _get_int("CONNECTOR_TIMEOUT", 15)
CONNECTOR_RETRY_DELAY = _get_int("CONNECTOR_RETRY_DELAY", 2)


def has_key(key_name: str) -> bool:
    """Check whether a given API key is configured (non-empty)."""
    mapping = {
        "brave": BRAVE_SEARCH_API_KEY,
        "serpapi": SERPAPI_API_KEY,
        "hibp": HIBP_API_KEY,
        "github": GITHUB_PAT,
        "llm": LLM_API_KEY,
    }
    return bool(mapping.get(key_name, ""))
