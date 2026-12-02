"""
GitHubConnector – public profile / email / commit metadata exposure.
====================================================================
Uses a personal access token (from .env GITHUB_PAT) for the user's OWN
account to read profile info, public emails, and recent commit metadata.
"""

from __future__ import annotations

from typing import Any, Dict, List

from backend.config import CONNECTOR_TIMEOUT, GITHUB_PAT

from .base import BaseConnector, RawFinding


class GitHubConnector(BaseConnector):
    @property
    def id(self) -> str:
        return "github"

    @property
    def name(self) -> str:
        return "GitHub (Public)"

    def is_available(self) -> bool:
        return bool(GITHUB_PAT)

    async def scan(self, profile: Dict[str, Any]) -> List[RawFinding]:
        try:
            import httpx
        except ImportError:
            return []

        headers = {
            "Authorization": f"Bearer {GITHUB_PAT}",
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": "PersonaGuard-SelfAudit",
        }

        findings: List[RawFinding] = []

        async with httpx.AsyncClient(timeout=CONNECTOR_TIMEOUT, headers=headers) as client:
            # 1. Authenticated user profile
            profile_findings = await self._check_profile(client, profile)
            findings.extend(profile_findings)

            # 2. Public emails
            email_findings = await self._check_emails(client)
            findings.extend(email_findings)

            # 3. Recent commit metadata
            commit_findings = await self._check_commits(client)
            findings.extend(commit_findings)

        return findings

    async def _check_profile(self, client, profile: Dict[str, Any]) -> List[RawFinding]:
        """Check the authenticated user's GitHub profile for exposed PII."""
        findings: List[RawFinding] = []

        try:
            resp = await client.get("https://api.github.com/user")
            if resp.status_code != 200:
                return []

            user = resp.json()

            # Check if real name is public
            if user.get("name"):
                findings.append(RawFinding(
                    source="GitHub (public)",
                    title="Full name visible on GitHub profile",
                    url=user.get("html_url", ""),
                    snippet=f"Profile displays: {user['name']}",
                    masked_value=self._mask_name(user["name"]),
                    category="Personal details",
                    severity="Low",
                    status="Open",
                    confidence=90,
                    recommended_action="Consider whether you want your full name on GitHub",
                    matched_fields=["name"],
                ))

            # Check if email is public
            if user.get("email"):
                findings.append(RawFinding(
                    source="GitHub (public)",
                    title="E-mail address visible on GitHub profile",
                    url=user.get("html_url", ""),
                    snippet=f"Public email: {user['email']}",
                    masked_value=self._mask_email(user["email"]),
                    category="Contact info",
                    severity="High",
                    status="Open",
                    confidence=95,
                    recommended_action="Remove public email from GitHub profile settings",
                    matched_fields=["email"],
                ))

            # Check if location is public
            if user.get("location"):
                findings.append(RawFinding(
                    source="GitHub (public)",
                    title="Location visible on GitHub profile",
                    url=user.get("html_url", ""),
                    snippet=f"Location: {user['location']}",
                    masked_value=user["location"][:10] + "...",
                    category="Personal details",
                    severity="Medium",
                    status="Open",
                    confidence=85,
                    recommended_action="Consider removing your location from your GitHub profile",
                    matched_fields=["location"],
                ))

            # Check if bio reveals personal info
            if user.get("bio") and len(user["bio"]) > 20:
                findings.append(RawFinding(
                    source="GitHub (public)",
                    title="Bio on GitHub profile may reveal personal details",
                    url=user.get("html_url", ""),
                    snippet=f"Bio: {user['bio'][:80]}...",
                    masked_value=user["bio"][:30] + "...",
                    category="Social profile",
                    severity="Low",
                    status="Open",
                    confidence=60,
                    recommended_action="Review your GitHub bio for sensitive information",
                    matched_fields=["bio"],
                ))

        except Exception:
            pass  # Non-fatal

        return findings

    async def _check_emails(self, client) -> List[RawFinding]:
        """Check for public emails via the /user/emails endpoint."""
        findings: List[RawFinding] = []

        try:
            resp = await client.get("https://api.github.com/user/emails")
            if resp.status_code != 200:
                return []

            emails = resp.json()
            for em in emails:
                if em.get("visibility") == "public" or not em.get("visibility"):
                    addr = em.get("email", "")
                    # Skip noreply addresses
                    if "noreply" in addr.lower():
                        continue
                    findings.append(RawFinding(
                        source="GitHub (public)",
                        title="E-mail address exposed in GitHub account",
                        url="https://github.com/settings/emails",
                        snippet=f"Email {addr} is associated with your account",
                        masked_value=self._mask_email(addr),
                        category="Contact info",
                        severity="Medium",
                        status="Open",
                        confidence=80,
                        recommended_action="Set email visibility to private in GitHub settings",
                        matched_fields=["email"],
                    ))

        except Exception:
            pass

        return findings

    async def _check_commits(self, client) -> List[RawFinding]:
        """Check recent commits for exposed personal emails in commit metadata."""
        findings: List[RawFinding] = []

        try:
            # Get user's repos
            resp = await client.get(
                "https://api.github.com/user/repos",
                params={"sort": "pushed", "per_page": 5, "type": "public"},
            )
            if resp.status_code != 200:
                return []

            repos = resp.json()
            seen_emails: set = set()

            for repo in repos[:5]:
                owner = repo.get("owner", {}).get("login", "")
                repo_name = repo.get("name", "")
                try:
                    commits_resp = await client.get(
                        f"https://api.github.com/repos/{owner}/{repo_name}/commits",
                        params={"per_page": 5},
                    )
                    if commits_resp.status_code != 200:
                        continue

                    for commit in commits_resp.json():
                        commit_data = commit.get("commit", {})
                        for field in ("author", "committer"):
                            info = commit_data.get(field, {})
                            email = info.get("email", "")
                            if (
                                email
                                and "noreply" not in email.lower()
                                and email not in seen_emails
                            ):
                                seen_emails.add(email)
                                findings.append(RawFinding(
                                    source="GitHub (public)",
                                    title=f"Commit history exposes personal e-mail in {repo_name}",
                                    url=commit.get("html_url", ""),
                                    snippet=f"Commit {field} email: {email}",
                                    masked_value=self._mask_email(email),
                                    category="Contact info",
                                    severity="High",
                                    status="Open",
                                    confidence=92,
                                    recommended_action="Use the no-reply commit e-mail in git config",
                                    matched_fields=["email", "commit_metadata"],
                                ))
                except Exception:
                    continue

        except Exception:
            pass

        return findings

    @staticmethod
    def _mask_email(email: str) -> str:
        if "@" not in email:
            return email[:2] + "***"
        local, domain = email.split("@", 1)
        return local[:3] + "***@" + domain

    @staticmethod
    def _mask_name(name: str) -> str:
        parts = name.split()
        if len(parts) >= 2:
            return parts[0] + " " + parts[-1][0] + "."
        return name[:3] + "..."
