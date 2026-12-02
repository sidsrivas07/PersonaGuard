"""
NameSearchConnector – web search for the user's own name only.
==============================================================
- Search term is ALWAYS taken from the verified profile (name + city/handle).
- NO free-text "search any person" input.
- Backend enforces: search subject == authenticated user's registered profile.
- Supports Brave Search API or SerpApi (chosen by env).
- Results start as status="needs_confirmation" with "Is this you?" UI.
- De-duplicates by canonical URL; caches responses (TTL 24h).
- Shows "search quota reached, using cached results" when needed.
"""

from __future__ import annotations

import hashlib
import json
import re
import time
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from backend.config import (
    BRAVE_SEARCH_API_KEY,
    CONNECTOR_TIMEOUT,
    NAME_SEARCH_PROVIDER,
    SERPAPI_API_KEY,
    has_key,
)

from .base import BaseConnector, RawFinding

# In-memory response cache (TTL 24h).  In production use Redis or similar.
_cache: Dict[str, tuple[float, List[dict]]] = {}
_CACHE_TTL = 86400  # 24 hours


def _cache_key(queries: List[str]) -> str:
    blob = json.dumps(sorted(queries), sort_keys=True)
    return hashlib.sha256(blob.encode()).hexdigest()


def _canonical_url(url: str) -> str:
    """Normalise a URL for de-duplication."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}{parsed.path}".rstrip("/").lower()


def _build_queries(profile: Dict[str, Any]) -> List[str]:
    """
    Build 3-5 search queries from the user's verified profile.
    Never uses free-text input.
    """
    name = profile.get("fullName", "").strip()
    if not name:
        return []

    queries = [f'"{name}"']

    city = profile.get("city", "").strip()
    if city:
        queries.append(f'"{name}" {city}')

    email = profile.get("email", "").strip()
    if email:
        # Use domain hint, not full email
        domain = email.split("@")[-1] if "@" in email else ""
        if domain:
            queries.append(f'"{name}" @{domain}')

    phone = profile.get("phone", "").strip()
    if phone:
        # Use last 4 digits as a hint pattern, never the full number
        digits = re.sub(r"\D", "", phone)
        if len(digits) >= 4:
            queries.append(f'"{name}" {digits[-4:]}')

    handles = profile.get("handles", {})
    if isinstance(handles, dict):
        for platform, handle in handles.items():
            if handle:
                queries.append(f'"{name}" {handle}')
                break  # one handle query is enough

    return queries[:5]


class NameSearchConnector(BaseConnector):
    quota_reached = False
    used_cache = False
    @property
    def id(self) -> str:
        return "name_search"

    @property
    def name(self) -> str:
        return "Public Web Search"

    def is_available(self) -> bool:
        if NAME_SEARCH_PROVIDER == "brave":
            return bool(BRAVE_SEARCH_API_KEY)
        elif NAME_SEARCH_PROVIDER == "serpapi":
            return bool(SERPAPI_API_KEY)
        return False

    async def scan(self, profile: Dict[str, Any]) -> List[RawFinding]:
        self.quota_reached = False
        self.used_cache = False
        queries = _build_queries(profile)
        if not queries:
            return []

        cache_k = _cache_key(queries)

        # Check cache first
        if cache_k in _cache:
            ts, cached_results = _cache[cache_k]
            if time.time() - ts < _CACHE_TTL:
                self.used_cache = True
                return self._normalise(cached_results, cached=True)

        # Try live search
        raw_results = await self._search_live(queries)

        if raw_results is not None:
            _cache[cache_k] = (time.time(), raw_results)
            return self._normalise(raw_results, cached=False)

        # Quota exhausted or error — return cached if available
        if cache_k in _cache:
            _, cached_results = _cache[cache_k]
            self.used_cache = True
            return self._normalise(cached_results, cached=True)

        return []

    async def _search_live(self, queries: List[str]) -> Optional[List[dict]]:
        """Call the configured search API. Returns raw result dicts or None on failure."""
        try:
            import httpx
        except ImportError:
            return None

        all_results: List[dict] = []
        seen_urls: set[str] = set()

        async with httpx.AsyncClient(timeout=CONNECTOR_TIMEOUT) as client:
            for query in queries:
                try:
                    results = await self._query_api(client, query)
                    for r in results:
                        canon = _canonical_url(r.get("url", ""))
                        if canon and canon not in seen_urls:
                            seen_urls.add(canon)
                            all_results.append(r)
                except Exception as exc:
                    if "quota" in str(exc).lower():
                        self.quota_reached = True
                    # Individual query failure is not fatal
                    continue

        return all_results if all_results else None

    async def _query_api(self, client, query: str) -> List[dict]:
        """Dispatch to Brave or SerpApi."""
        if NAME_SEARCH_PROVIDER == "brave":
            return await self._query_brave(client, query)
        elif NAME_SEARCH_PROVIDER == "serpapi":
            return await self._query_serpapi(client, query)
        return []

    async def _query_brave(self, client, query: str) -> List[dict]:
        resp = await client.get(
            "https://api.search.brave.com/res/v1/web/search",
            params={"q": query, "count": 10},
            headers={
                "Accept": "application/json",
                "Accept-Encoding": "gzip",
                "X-Subscription-Token": BRAVE_SEARCH_API_KEY,
            },
        )
        if resp.status_code == 429:
            raise Exception("Brave Search quota reached")
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("web", {}).get("results", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "snippet": item.get("description", ""),
            })
        return results

    async def _query_serpapi(self, client, query: str) -> List[dict]:
        resp = await client.get(
            "https://serpapi.com/search.json",
            params={"q": query, "api_key": SERPAPI_API_KEY, "num": 10},
        )
        if resp.status_code == 429:
            raise Exception("SerpApi quota reached")
        resp.raise_for_status()
        data = resp.json()
        results = []
        for item in data.get("organic_results", []):
            results.append({
                "title": item.get("title", ""),
                "url": item.get("link", ""),
                "snippet": item.get("snippet", ""),
            })
        return results

    def _normalise(self, raw_results: List[dict], cached: bool) -> List[RawFinding]:
        """Convert raw search results into RawFinding objects.
        All name-search results start as needs_confirmation."""
        findings: List[RawFinding] = []
        for r in raw_results:
            findings.append(RawFinding(
                source="Public web search" + (" (cached)" if cached else ""),
                title=r.get("title", "Web result"),
                url=r.get("url", ""),
                snippet=r.get("snippet", ""),
                category="Personal details",
                severity="Medium",  # classifier will refine
                status="needs_confirmation",
                confidence=60,
                recommended_action="Review this result and confirm whether it refers to you.",
                matched_fields=["name"],
            ))
        return findings
