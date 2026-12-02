import asyncio
import time

from backend.connectors.name_search import NameSearchConnector, _build_queries, _cache, _cache_key


def test_quota_falls_back_to_cached_results(monkeypatch):
    profile = {"fullName": "Demo User", "email": "demo@example.invalid", "phone": ""}
    key = _cache_key(_build_queries(profile))
    _cache[key] = (time.time() - 100000, [{"title": "Possible listing", "url": "https://example.invalid/listing"}])
    connector = NameSearchConnector()

    async def quota(_queries):
        connector.quota_reached = True
        return None

    monkeypatch.setattr(connector, "_search_live", quota)
    try:
        result = asyncio.run(connector.execute(profile))
        assert result.quota_reached
        assert result.used_cache
        assert result.findings[0].status == "needs_confirmation"
    finally:
        _cache.pop(key, None)
