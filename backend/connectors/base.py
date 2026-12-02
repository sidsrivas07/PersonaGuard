"""
BaseConnector — abstract interface for every data-source connector.
===================================================================

Strategy pattern: each source is a plug-in that implements `scan()`.
The scan engine calls all connectors in parallel, handling timeouts,
retries, and graceful skip-on-failure so a single broken source never
takes down the whole scan.
"""

from __future__ import annotations

import asyncio
import json
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Dict, List, Optional
import httpx

from backend.config import CONNECTOR_TIMEOUT, CONNECTOR_RETRY_DELAY


class SourceStatus(str, Enum):
    IDLE = "idle"
    SCANNING = "scanning"
    DONE = "done"
    SKIPPED = "skipped"
    CACHED = "cached"
    FAILED = "failed"


@dataclass
class RawFinding:
    """Normalised finding produced by a connector before classification."""
    source: str
    title: str
    url: str = ""
    snippet: str = ""
    matched_fields: list[str] = field(default_factory=list)
    masked_value: str = ""
    category: str = "Personal details"
    severity: str = "Medium"       # default; classifier may override
    status: str = "Open"           # or "needs_confirmation"
    confidence: int = 75
    recommended_action: str = ""
    raw_data: dict = field(default_factory=dict)


@dataclass
class ConnectorResult:
    """What a connector returns after scan()."""
    connector_id: str
    connector_name: str
    status: SourceStatus
    findings: List[RawFinding] = field(default_factory=list)
    cached: bool = False
    error: Optional[str] = None
    duration_ms: int = 0
    quota_reached: bool = False
    used_cache: bool = False


class BaseConnector(ABC):
    """
    Every connector must implement:
      - id:   short slug like "name_search", "hibp", "github", "cached_demo"
      - name: human label like "Public Web Search"
      - scan(profile) -> list[RawFinding]
      - is_available() -> whether the connector can run live right now
    """

    @property
    @abstractmethod
    def id(self) -> str: ...

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    async def scan(self, profile: Dict[str, Any]) -> List[RawFinding]:
        """Run the live scan.  Raise on unrecoverable failure."""
        ...

    def is_available(self) -> bool:
        """Return True if the connector has the credentials/config to run live."""
        return True

    # ── Built-in timeout + retry-once wrapper ────────────────────────

    async def execute(self, profile: Dict[str, Any]) -> ConnectorResult:
        """
        Run scan() with timeout, single retry, and graceful failure.
        Returns a ConnectorResult regardless of outcome.
        """
        start = time.monotonic()

        for attempt in range(2):  # original + 1 retry
            try:
                findings = await asyncio.wait_for(
                    self.scan(profile),
                    timeout=CONNECTOR_TIMEOUT,
                )
                elapsed = int((time.monotonic() - start) * 1000)
                return ConnectorResult(
                    connector_id=self.id,
                    connector_name=self.name,
                    status=SourceStatus.DONE,
                    findings=findings,
                    cached=False,
                    duration_ms=elapsed,
                    quota_reached=getattr(self, "quota_reached", False),
                    used_cache=getattr(self, "used_cache", False),
                )
            except (asyncio.TimeoutError, httpx.TimeoutException):
                if attempt == 0:
                    await asyncio.sleep(CONNECTOR_RETRY_DELAY)
                    continue
                elapsed = int((time.monotonic() - start) * 1000)
                return ConnectorResult(
                    connector_id=self.id,
                    connector_name=self.name,
                    status=SourceStatus.FAILED,
                    error=f"{self.name} timed out",
                    duration_ms=elapsed,
                )
            except httpx.HTTPStatusError as exc:
                status_code = exc.response.status_code
                if status_code == 429:
                    return ConnectorResult(connector_id=self.id, connector_name=self.name,
                                           status=SourceStatus.FAILED, error="quota reached (HTTP 429)",
                                           duration_ms=int((time.monotonic() - start) * 1000), quota_reached=True)
                if attempt == 0:
                    await asyncio.sleep(CONNECTOR_RETRY_DELAY)
                    continue
                return ConnectorResult(connector_id=self.id, connector_name=self.name,
                                       status=SourceStatus.FAILED, error=f"HTTP {status_code} from {self.name}",
                                       duration_ms=int((time.monotonic() - start) * 1000))
            except json.JSONDecodeError:
                return ConnectorResult(connector_id=self.id, connector_name=self.name,
                                       status=SourceStatus.FAILED, error="malformed JSON response",
                                       duration_ms=int((time.monotonic() - start) * 1000))
            except Exception:
                if attempt == 0:
                    await asyncio.sleep(CONNECTOR_RETRY_DELAY)
                    continue
                elapsed = int((time.monotonic() - start) * 1000)
                return ConnectorResult(
                    connector_id=self.id,
                    connector_name=self.name,
                    status=SourceStatus.FAILED,
                    error=f"{self.name} failed; try cached mode or retry later",
                    duration_ms=elapsed,
                )

        # Should never reach here, but safety net
        elapsed = int((time.monotonic() - start) * 1000)
        return ConnectorResult(
            connector_id=self.id,
            connector_name=self.name,
            status=SourceStatus.FAILED,
            error=f"{self.name}: unknown failure",
            duration_ms=elapsed,
        )
