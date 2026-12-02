"""Connector for the allow-listed localhost fake web. No arbitrary URLs accepted."""

from urllib.parse import urlparse

import httpx

from backend.config import _get
from backend.connectors.base import BaseConnector, RawFinding


SOURCES = ("social", "directory", "news", "forum", "breach",
           "failure_timeout", "failure_http500", "failure_quota", "failure_malformed")


def sandbox_base_url():
    raw = _get("SANDBOX_BASE_URL", "http://localhost:9000").rstrip("/")
    parsed = urlparse(raw)
    if parsed.scheme != "http" or parsed.hostname not in ("localhost", "127.0.0.1") or parsed.port != 9000 or parsed.path:
        raise ValueError("SANDBOX_BASE_URL must be http://localhost:9000 or http://127.0.0.1:9000")
    return raw


class SandboxConnector(BaseConnector):
    def __init__(self, source: str):
        if source not in SOURCES:
            raise ValueError("Unknown sandbox source")
        self.source = source

    @property
    def id(self):
        return f"sandbox_{self.source}"

    @property
    def name(self):
        return f"Sandbox {self.source.replace('_', ' ').title()}"

    async def scan(self, profile):
        base = sandbox_base_url()
        email = profile.get("email", "").lower()
        async with httpx.AsyncClient(timeout=2.0) as client:
            if self.source.startswith("failure_"):
                endpoint = self.source.removeprefix("failure_")
                response = await client.get(f"{base}/api/fail/{endpoint}")
                response.raise_for_status()
                response.json()
                return []
            if self.source == "breach":
                response = await client.get(f"{base}/api/breach", params={"email": email})
                response.raise_for_status()
                breach = response.json()
                if not breach:
                    return []
                return [RawFinding(source=self.name, title=breach["title"],
                                   url=f"{base}/api/breach?email={email}",
                                   snippet="Invented breach fixture", category=breach["category"],
                                   severity=breach["severity"], status=breach["status"],
                                   matched_fields=["email"], recommended_action="Change the affected password.",
                                   raw_data={"curated": True})]
            response = await client.get(f"{base}/api/index", params={"email": email, "source": self.source})
            response.raise_for_status()
            entries = response.json()
            findings = []
            for item in entries:
                path = urlparse(item["url"]).path
                if not path.startswith(("/social/", "/directory/", "/news/", "/forum/")):
                    continue
                url = f"{base}{path}"
                page = await client.get(url)
                page.raise_for_status()
                # The local index is ground truth; require actual page evidence too.
                if item["title"] not in page.text:
                    continue
                findings.append(RawFinding(source=self.name, title=item["title"], url=url,
                                           snippet=item["body"], category=item["category"],
                                           severity=item["severity"], status=item["status"],
                                           matched_fields=["name"] if item["status"] == "needs_confirmation" else ["name", "email"],
                                           confidence=60 if item["status"] == "needs_confirmation" else 95,
                                           recommended_action="Review this fake page and request a removal if needed.",
                                           raw_data={"curated": True}))
            return findings
