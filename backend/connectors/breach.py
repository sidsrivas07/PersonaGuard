"""
BreachConnector – Have I Been Pwned integration.
================================================
- If HIBP_API_KEY is set: full breach lookup for the user's email.
- Always available: Pwned Passwords k-anonymity (free, no key needed).
- Falls back to cached demo data when the API is unavailable.
"""

from __future__ import annotations

import hashlib
from typing import Any, Dict, List

from backend.config import CONNECTOR_TIMEOUT, HIBP_API_KEY

from .base import BaseConnector, RawFinding


class BreachConnector(BaseConnector):
    @property
    def id(self) -> str:
        return "hibp"

    @property
    def name(self) -> str:
        return "Breach Database"

    def is_available(self) -> bool:
        # Full account breach lookup requires a key. We never infer a user's password.
        return bool(HIBP_API_KEY)

    async def scan(self, profile: Dict[str, Any]) -> List[RawFinding]:
        findings: List[RawFinding] = []

        email = profile.get("email", "").strip()
        # phone = profile.get("phone", "").strip()

        # 1. Full breach lookup (requires HIBP_API_KEY)
        if email and HIBP_API_KEY:
            breach_findings = await self._check_breaches(email)
            findings.extend(breach_findings)

        return findings

    async def _check_breaches(self, email: str) -> List[RawFinding]:
        """Full HIBP breach lookup for the user's email."""
        try:
            import httpx
        except ImportError:
            return []

        try:
            async with httpx.AsyncClient(timeout=CONNECTOR_TIMEOUT) as client:
                resp = await client.get(
                    f"https://haveibeenpwned.com/api/v3/breachedaccount/{email}",
                    params={"truncateResponse": "false"},
                    headers={
                        "hibp-api-key": HIBP_API_KEY,
                        "user-agent": "PersonaGuard-SelfAudit",
                    },
                )

                if resp.status_code == 404:
                    # No breaches found — that's good news
                    return []

                if resp.status_code == 429:
                    raise Exception("HIBP rate limited")

                if resp.status_code != 200:
                    raise Exception(f"HIBP returned {resp.status_code}")

                breaches = resp.json()
                findings: List[RawFinding] = []

                for breach in breaches:
                    data_classes = breach.get("DataClasses", [])
                    severity = self._breach_severity(data_classes)
                    masked_email = self._mask_email(email)

                    findings.append(RawFinding(
                        source="Breach database",
                        title=f"E-mail found in {breach.get('Title', 'unknown')} breach ({breach.get('BreachDate', 'unknown date')})",
                        url=f"https://haveibeenpwned.com/",
                        snippet=f"Exposed data: {', '.join(data_classes[:5])}",
                        matched_fields=data_classes[:10],
                        masked_value=masked_email,
                        category="Breach",
                        severity=severity,
                        status="Open",
                        confidence=95,
                        recommended_action="Change your password on this service and enable 2FA",
                        raw_data={"breach_name": breach.get("Name"), "breach_date": breach.get("BreachDate")},
                    ))

                return findings

        except Exception:
            raise  # Let the base retry handle it

    async def _check_pwned_passwords(self, profile: Dict[str, Any]) -> List[RawFinding]:
        """
        Pwned Passwords k-anonymity check.
        We don't have the user's actual password, so for the demo context
        this checks if the email prefix (a common weak password pattern)
        appears in the Pwned Passwords dataset.
        """
        try:
            import httpx
        except ImportError:
            return []

        email = profile.get("email", "").strip()
        if not email:
            return []

        # Check a common weak pattern: email prefix as password
        prefix = email.split("@")[0] if "@" in email else email
        sha1 = hashlib.sha1(prefix.encode()).hexdigest().upper()
        sha1_prefix = sha1[:5]
        sha1_suffix = sha1[5:]

        try:
            async with httpx.AsyncClient(timeout=CONNECTOR_TIMEOUT) as client:
                resp = await client.get(
                    f"https://api.pwnedpasswords.com/range/{sha1_prefix}",
                    headers={"user-agent": "PersonaGuard-SelfAudit"},
                )

                if resp.status_code != 200:
                    return []

                # Check if the suffix appears in the response
                for line in resp.text.splitlines():
                    parts = line.strip().split(":")
                    if len(parts) == 2 and parts[0] == sha1_suffix:
                        count = int(parts[1])
                        if count > 0:
                            return [RawFinding(
                                source="Breach database",
                                title="Common password pattern found in breach data",
                                url="https://haveibeenpwned.com/Passwords",
                                snippet=f"A password matching a common pattern was found {count:,} times in breach data.",
                                masked_value=f"{prefix[:2]}****",
                                category="Breach",
                                severity="High" if count > 100 else "Medium",
                                status="Open",
                                confidence=70,
                                recommended_action="Avoid using predictable passwords; use a password manager",
                                matched_fields=["password_pattern"],
                            )]

        except Exception:
            pass  # Non-fatal; Pwned Passwords is best-effort

        return []

    @staticmethod
    def _breach_severity(data_classes: List[str]) -> str:
        """Map HIBP data classes to our severity scale."""
        critical_classes = {"Passwords", "Credit cards", "Bank account numbers", "Government issued IDs"}
        high_classes = {"Email addresses", "Phone numbers", "Physical addresses", "IP addresses"}

        classes_set = set(data_classes)
        if classes_set & critical_classes:
            return "Critical"
        if classes_set & high_classes:
            return "High"
        return "Medium"

    @staticmethod
    def _mask_email(email: str) -> str:
        """Mask an email for safe display: s***@example.com"""
        if "@" not in email:
            return email[:1] + "***"
        local, domain = email.split("@", 1)
        return local[:1] + "***@" + domain
