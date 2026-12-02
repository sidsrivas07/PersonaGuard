"""
Scan Engine – orchestrates the connector pool.
===============================================
Runs all connectors in parallel, merges results, handles per-source
fallback to cached data when DEMO_MODE is hybrid, and streams status
updates for the scan checklist UI.
"""

from __future__ import annotations

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional

from backend.config import DemoMode, get_demo_mode
from backend.connectors import get_all_connectors
from backend.connectors.base import BaseConnector, ConnectorResult, RawFinding, SourceStatus
from backend.connectors.cached_demo import CachedDemoConnector
from backend.connectors.sandbox import SandboxConnector, SOURCES as SANDBOX_SOURCES


# Human-readable source names mapped to connector IDs
SOURCE_DISPLAY_NAMES = {
    "name_search": "Public Web Search",
    "hibp": "Breach Database",
    "github": "GitHub (Public)",
    "cached_demo": "Cached Demo Data",
}


@dataclass
class ScanProgress:
    """Real-time status of each source during a scan."""
    connector_id: str
    connector_name: str
    status: SourceStatus
    findings_count: int = 0
    cached: bool = False
    error: Optional[str] = None
    duration_ms: int = 0
    quota_reached: bool = False
    used_cache: bool = False


@dataclass
class ScanResult:
    """Final result of a complete scan run."""
    scan_id: str
    mode: str                                       # "live", "cached", "hybrid"
    total_findings: int = 0
    total_sources: int = 0
    sources_live: int = 0
    sources_cached: int = 0
    sources_skipped: int = 0
    duration_ms: int = 0
    source_results: List[ScanProgress] = field(default_factory=list)
    findings: List[RawFinding] = field(default_factory=list)


async def run_scan(
    profile: Dict[str, Any],
    scan_id: str = "",
    on_progress: Optional[Callable[[ScanProgress], None]] = None,
    mode: Optional[DemoMode] = None,
) -> ScanResult:
    """
    Execute the full connector pool scan.

    In cached mode:  only CachedDemoConnector runs.
    In live mode:    all connectors run; failed ones are skipped (not cached).
    In hybrid mode:  all connectors run; failed/unavailable ones fall back to cached.
    """
    start = time.monotonic()
    mode = mode or get_demo_mode()
    cached_connector = CachedDemoConnector()
    connectors = ([SandboxConnector(source) for source in SANDBOX_SOURCES]
                  if mode == DemoMode.SANDBOX else get_all_connectors())

    result = ScanResult(scan_id=scan_id, mode=mode.value)

    if mode == DemoMode.CACHED:
        # Pure cached mode — only run the cached demo connector
        progress = ScanProgress(
            connector_id=cached_connector.id,
            connector_name=cached_connector.name,
            status=SourceStatus.SCANNING,
        )
        if on_progress:
            on_progress(progress)

        cr = await cached_connector.execute(profile)
        progress.status = SourceStatus.CACHED
        progress.findings_count = len(cr.findings)
        progress.cached = True
        progress.duration_ms = cr.duration_ms
        progress.quota_reached = cr.quota_reached
        progress.used_cache = cr.used_cache
        if on_progress:
            on_progress(progress)

        result.findings = cr.findings
        result.total_findings = len(cr.findings)
        source_names = sorted({finding.source for finding in cr.findings})
        result.total_sources = len(source_names)
        result.sources_cached = len(source_names)
        result.source_results = [ScanProgress(connector_id=f"cached_{index}", connector_name=name,
                                              status=SourceStatus.CACHED,
                                              findings_count=sum(f.source == name for f in cr.findings),
                                              cached=True, used_cache=True)
                                 for index, name in enumerate(source_names)]
        result.duration_ms = int((time.monotonic() - start) * 1000)
        return result

    # Live or Hybrid mode — run all real connectors in parallel
    # (excluding cached_demo, which is used only as fallback)
    real_connectors = [c for c in connectors if c.id != "cached_demo"]
    all_findings: List[RawFinding] = []

    # Fire all connectors concurrently
    async def _run_one(connector: BaseConnector) -> tuple[BaseConnector, ConnectorResult]:
        progress = ScanProgress(
            connector_id=connector.id,
            connector_name=connector.name,
            status=SourceStatus.SCANNING,
        )
        if on_progress:
            on_progress(progress)

        if not connector.is_available():
            if mode == DemoMode.HYBRID:
                # Fall back to cached
                cached_findings = _get_cached_for(connector, cached_connector)
                progress.status = SourceStatus.CACHED
                progress.findings_count = len(cached_findings)
                progress.cached = True
                progress.error = f"{connector.name} is unavailable; using cached results"
                if on_progress:
                    on_progress(progress)
                return connector, ConnectorResult(
                    connector_id=connector.id,
                    connector_name=connector.name,
                    status=SourceStatus.CACHED,
                    findings=cached_findings,
                    cached=True,
                    used_cache=True,
                    error=progress.error,
                )
            else:
                progress.status = SourceStatus.SKIPPED
                progress.error = f"No API key configured for {connector.name}"
                if on_progress:
                    on_progress(progress)
                return connector, ConnectorResult(
                    connector_id=connector.id,
                    connector_name=connector.name,
                    status=SourceStatus.SKIPPED,
                    error=progress.error,
                )

        cr = await connector.execute(profile)

        if cr.used_cache:
            cr.status = SourceStatus.CACHED
            cr.cached = True

        if (cr.status == SourceStatus.FAILED or (cr.quota_reached and not cr.findings)) and mode == DemoMode.HYBRID:
            # Fallback to cached data for this source
            cached_findings = _get_cached_for(connector, cached_connector)
            cr.findings = cached_findings
            cr.status = SourceStatus.CACHED
            cr.cached = True
            cr.used_cache = True
            cr.error = cr.error or f"{connector.name} quota reached; using cached results"

        progress.status = cr.status
        progress.findings_count = len(cr.findings)
        progress.cached = cr.cached
        progress.error = cr.error
        progress.duration_ms = cr.duration_ms
        if on_progress:
            on_progress(progress)

        return connector, cr

    tasks = [_run_one(c) for c in real_connectors]
    completed = await asyncio.gather(*tasks, return_exceptions=True)

    for item in completed:
        if isinstance(item, Exception):
            continue
        connector, cr = item
        sp = ScanProgress(
            connector_id=cr.connector_id,
            connector_name=cr.connector_name,
            status=cr.status,
            findings_count=len(cr.findings),
            cached=cr.cached,
            error=cr.error,
            duration_ms=cr.duration_ms,
            quota_reached=cr.quota_reached,
            used_cache=cr.used_cache,
        )
        result.source_results.append(sp)
        all_findings.extend(cr.findings)

        if cr.status == SourceStatus.DONE:
            result.sources_live += 1
        elif cr.status == SourceStatus.CACHED:
            result.sources_cached += 1
        elif cr.status in (SourceStatus.SKIPPED, SourceStatus.FAILED):
            result.sources_skipped += 1

    result.findings = all_findings
    result.total_findings = len(all_findings)
    result.total_sources = len(real_connectors)
    result.duration_ms = int((time.monotonic() - start) * 1000)
    return result


def _get_cached_for(connector: BaseConnector, cached: CachedDemoConnector) -> List[RawFinding]:
    """Return cached demo findings that match the connector's source type."""
    source_map = {
        "name_search": "Public web search",
        "hibp": "Breach database",
        "github": "GitHub (public)",
    }
    source_name = source_map.get(connector.id, "")
    if source_name:
        return cached.get_findings_for_source(source_name)
    return []
