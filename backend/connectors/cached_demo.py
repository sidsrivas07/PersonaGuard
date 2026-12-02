"""
CachedDemoConnector – returns curated seed data as a fallback.
==============================================================
Used when DEMO_MODE=cached, or when a live source is down / rate-limited.
Loads the same 27 findings from the database seed data so the demo never fails.
"""

from __future__ import annotations

from typing import Any, Dict, List

from .base import BaseConnector, RawFinding

# Curated demo findings — mirrors the seed data in database.py
# Grouped by source for the scan checklist UI.
_DEMO_FINDINGS: List[Dict[str, Any]] = [
    # ── Breach database (3 items) ────────────────────────────────────
    {"title": "E-mail found in a 2021 credential dump", "source": "Breach database", "category": "Breach", "severity": "Critical", "masked_value": "s***@example.com", "recommended_action": "Change password and enable 2FA", "confidence": 94},
    {"title": "Password hash in a simulated paste dump", "source": "Breach database", "category": "Breach", "severity": "Critical", "masked_value": "sha256:7f83b165...", "recommended_action": "Change reused passwords; use a password manager", "confidence": 92},
    {"title": "Phone and e-mail in a leaked marketing list", "source": "Breach database", "category": "Contact info", "severity": "Critical", "masked_value": "+91 98****21", "recommended_action": "Change credentials and watch for phishing", "confidence": 89},
    # ── Public web search (11 items) ─────────────────────────────────
    {"title": "Date of birth and home address in a directory listing", "source": "Public web search", "category": "Personal details", "severity": "Critical", "masked_value": "14/08/****, 42 Elm St.", "recommended_action": "Send a removal request to the directory", "confidence": 91, "url": "https://example.invalid/personaguard-demo/listing"},
    {"title": "Old forum profile lists phone number", "source": "Public web search", "category": "Contact info", "severity": "High", "masked_value": "+91 91****34", "recommended_action": "Edit or delete the forum profile", "confidence": 84},
    {"title": "Public résumé PDF shows home address", "source": "Public web search", "category": "Personal details", "severity": "High", "masked_value": "Flat 4B, Green Park...", "recommended_action": "Remove the address from the résumé", "confidence": 86},
    {"title": "Handle linked to full name on an old account", "source": "Public web search", "category": "Social profile", "severity": "High", "masked_value": "@sid_srivas07", "recommended_action": "Review account visibility", "confidence": 82},
    {"title": "Public friends list reveals family members", "source": "Public web search", "category": "Social profile", "severity": "High", "masked_value": "8 close relatives visible", "recommended_action": "Set the friends list to private", "confidence": 80},
    {"title": "Old Q&A profile uses real name", "source": "Public web search", "category": "Social profile", "severity": "Medium", "masked_value": 'User "Siddhant S."', "recommended_action": "Deactivate the unused profile", "confidence": 81},
    {"title": "Alumni directory lists graduation year", "source": "Public web search", "category": "Personal details", "severity": "Medium", "masked_value": "B.Tech, Class of 202*", "recommended_action": "Ask the directory to hide it", "confidence": 75},
    {"title": "Event attendance list is public", "source": "Public web search", "category": "Social profile", "severity": "Medium", "masked_value": "PersonaConf 2026 attendee", "recommended_action": "Make attendance private", "confidence": 77},
    {"title": "Username reused on a gaming forum", "source": "Public web search", "category": "Social profile", "severity": "Low", "masked_value": "sid_gamer_99", "recommended_action": "Use unique usernames", "confidence": 72},
    {"title": "Search snippet shows full name", "source": "Public web search", "category": "Personal details", "severity": "Low", "masked_value": "Siddhant Srivastava", "recommended_action": "No action needed; monitor", "confidence": 68},
    {"title": "Username appears on a public tag page", "source": "Public web search", "category": "Social profile", "severity": "Low", "masked_value": "@sid_srivas07 tagged in 2 photos", "recommended_action": "No action needed; monitor", "confidence": 66},
    # ── LinkedIn (public) (4 items) ──────────────────────────────────
    {"title": "Mobile number visible on public profile", "source": "LinkedIn (public)", "category": "Contact info", "severity": "High", "masked_value": "+91 90****00", "recommended_action": "Hide contact info", "confidence": 88},
    {"title": "Bio shows city and workplace", "source": "LinkedIn (public)", "category": "Social profile", "severity": "Medium", "masked_value": "Senior Engineer @ ...", "recommended_action": "Shorten the public bio", "confidence": 76},
    {"title": "Public follower count and interests", "source": "LinkedIn (public)", "category": "Social profile", "severity": "Low", "masked_value": "500+ connections visible", "recommended_action": "Limit who can see connections", "confidence": 70},
    {"title": "Outdated bio on inactive profile", "source": "LinkedIn (public)", "category": "Social profile", "severity": "Low", "masked_value": "Student at...", "recommended_action": "Update or remove the bio", "confidence": 67},
    # ── GitHub (public) (3 items) ────────────────────────────────────
    {"title": "Commit history exposes personal e-mail", "source": "GitHub (public)", "category": "Contact info", "severity": "High", "masked_value": "sid.srivas0402@***.com", "recommended_action": "Use the no-reply commit e-mail", "confidence": 85},
    {"title": "Public repos list a university e-mail", "source": "GitHub (public)", "category": "Contact info", "severity": "Medium", "masked_value": "sid@univ.edu", "recommended_action": "Replace with a no-reply address", "confidence": 83},
    {"title": "Starred repositories reveal interests", "source": "GitHub (public)", "category": "Social profile", "severity": "Low", "masked_value": "14 private tool forks", "recommended_action": "Hide starred repositories", "confidence": 69},
    # ── Personal blog (4 items) ──────────────────────────────────────
    {"title": "Home city, school name and date of birth", "source": "Personal blog, 2019", "category": "Personal details", "severity": "Medium", "masked_value": "Bengaluru, 199*", "recommended_action": "Request removal", "confidence": 79},
    {"title": "Public comments reveal daily routine", "source": "Personal blog, 2019", "category": "Personal details", "severity": "Medium", "masked_value": "3 posts with schedule info", "recommended_action": "Remove or edit the comments", "confidence": 78},
    {"title": "Old portfolio page shows age", "source": "Personal blog, 2019", "category": "Personal details", "severity": "Medium", "masked_value": "Age: 2*", "recommended_action": "Remove the age line", "confidence": 73},
    {"title": "Old blog post mentions hobbies", "source": "Personal blog, 2019", "category": "Personal details", "severity": "Low", "masked_value": "Rock climbing, photography", "recommended_action": "Archive the post", "confidence": 71},
    # ── Simulated demo dataset (2 items) ─────────────────────────────
    {"title": "Candidate image match on a public page (simulated)", "source": "Simulated demo dataset", "category": "Image match", "severity": "High", "masked_value": "candidate_1.jpg (91% sim)", "recommended_action": "Review the match, then confirm or reject it", "confidence": 91},
    {"title": "Profile photo reused across sites (simulated)", "source": "Simulated demo dataset", "category": "Image match", "severity": "Medium", "masked_value": "avatar_photo.png", "recommended_action": "Use different photos per site", "confidence": 74},
]


class CachedDemoConnector(BaseConnector):
    """Always-available fallback that returns curated demo data."""

    @property
    def id(self) -> str:
        return "cached_demo"

    @property
    def name(self) -> str:
        return "Cached Demo Data"

    def is_available(self) -> bool:
        return True  # always available

    async def scan(self, profile: Dict[str, Any]) -> List[RawFinding]:
        return [
            RawFinding(
                source=f["source"],
                title=f["title"],
                category=f["category"],
                severity=f["severity"],
                masked_value=f["masked_value"],
                recommended_action=f["recommended_action"],
                confidence=f["confidence"],
                status="Open",
                url=f.get("url", ""),
                raw_data={"curated": True},
            )
            for f in _DEMO_FINDINGS
        ]

    def get_findings_for_source(self, source_name: str) -> List[RawFinding]:
        """Return cached findings for a specific source (used as fallback by other connectors)."""
        return [
            RawFinding(
                source=f["source"],
                title=f["title"],
                category=f["category"],
                severity=f["severity"],
                masked_value=f["masked_value"],
                recommended_action=f["recommended_action"],
                confidence=f["confidence"],
                status="Open",
                url=f.get("url", ""),
                raw_data={"curated": True},
            )
            for f in _DEMO_FINDINGS
            if f["source"] == source_name
        ]
