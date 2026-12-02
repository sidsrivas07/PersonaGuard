"""Phase 2 backend integration, isolation, connector, and immutability tests."""

import asyncio
from datetime import datetime

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import backend.database as database
from backend.connectors.base import SourceStatus
from backend.connectors.breach import BreachConnector
from backend.connectors.github_connector import GitHubConnector
from backend.main import app


@pytest.fixture
def isolated_client(tmp_path, monkeypatch):
    db_file = tmp_path / "registry.db"
    test_engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    test_factory = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)

    monkeypatch.setattr(database, "DB_FILE", db_file)
    monkeypatch.setattr(database, "engine", test_engine)
    monkeypatch.setattr(database, "SessionLocal", test_factory)
    monkeypatch.setattr("backend.auth.SessionLocal", test_factory)
    monkeypatch.setattr("backend.main.SessionLocal", test_factory)
    monkeypatch.setenv("JWT_SECRET", "test-secret-key-at-least-32-characters-long!")
    monkeypatch.setenv("DEMO_MODE", "cached")

    database.init_db(db_engine=test_engine, session_factory=test_factory, seed_baseline=False)
    yield TestClient(app)
    test_engine.dispose()


def _register_and_login(client: TestClient, email: str, full_name: str, password: str = "StrongDemoPass123!"):
    reg = client.post("/api/auth/register", json={"email": email, "fullName": full_name, "password": password})
    assert reg.status_code == 200, reg.text
    login = client.post("/api/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200, login.text
    return login.json()["accessToken"]


def test_real_http_register_login_and_protected_route(isolated_client):
    assert isolated_client.get("/api/profile").status_code == 401
    token = _register_and_login(isolated_client, "alice@example.invalid", "Alice Demo")
    headers = {"Authorization": f"Bearer {token}"}
    prof = isolated_client.get("/api/profile", headers=headers)
    assert prof.status_code == 200
    assert prof.json()["email"] == "alice@example.invalid"
    assert prof.json()["fullName"] == "Alice Demo"


def test_classify_override_audit_and_cross_user_isolation(isolated_client):
    token_a = _register_and_login(isolated_client, "usera@example.invalid", "User A")
    token_b = _register_and_login(isolated_client, "userb@example.invalid", "User B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    # Give consent and run cached scan for User A to populate findings
    assert isolated_client.put("/api/profile", headers=headers_a, json={"consentGiven": True, "consentDate": "2026-12-02"}).status_code == 200
    scan_res = isolated_client.post("/api/scans/run-live", headers=headers_a, json={"subject": {"fullName": "User A", "email": "usera@example.invalid"}})
    assert scan_res.status_code == 200
    findings_a = isolated_client.get("/api/findings", headers=headers_a).json()
    fid = findings_a[0]["id"]

    # Override classification for User A
    patch_res = isolated_client.patch(f"/api/findings/{fid}/classify", headers=headers_a, json={"severity": "Low", "label": "Verified low risk"})
    assert patch_res.status_code == 200
    assert patch_res.json()["finding"]["severity"] == "Low"

    audit = isolated_client.get("/api/audit-log", headers=headers_a).json()
    assert any(e["action"] == "classification_overridden" and e["resourceId"] == str(fid) for e in audit)

    # User B has an isolated DB, so User B cannot access/override User A's finding
    cross = isolated_client.patch(f"/api/findings/{fid}/classify", headers=headers_b, json={"severity": "Critical"})
    assert cross.status_code == 404


def test_takedown_draft_dpdp_gdpr_and_toggle_resolves_finding(isolated_client):
    token = _register_and_login(isolated_client, "takedown@example.invalid", "Takedown User")
    headers = {"Authorization": f"Bearer {token}"}
    assert isolated_client.put("/api/profile", headers=headers, json={"consentGiven": True, "consentDate": "2026-12-02"}).status_code == 200
    isolated_client.post("/api/scans/run-live", headers=headers, json={"subject": {"fullName": "Takedown User", "email": "takedown@example.invalid"}})

    findings = isolated_client.get("/api/findings", headers=headers).json()
    with_url = next(f for f in findings if f.get("url"))

    draft_res = isolated_client.post(f"/api/findings/{with_url['id']}/takedown-draft", headers=headers, json={"recipient": "privacy@example.invalid"})
    assert draft_res.status_code == 200
    draft = draft_res.json()
    assert "Digital Personal Data Protection Act, 2023" in draft["body"]
    assert "Article 17" in draft["body"]
    assert with_url["url"] in draft["body"]

    req_res = isolated_client.post("/api/remediation/request-takedown", headers=headers, json={
        "findingId": with_url["id"],
        "recipient": draft["recipient"],
        "subject": draft["subject"],
        "body": draft["body"],
    })
    assert req_res.status_code == 200
    action = req_res.json()
    assert action["status"] == "Requested"
    assert (datetime.fromisoformat(action["followUpDate"]) - datetime.fromisoformat(action["requestedAt"])).days == 14

    # Toggle the takedown-created action -> should resolve the linked singular finding_id
    tog_res = isolated_client.post(f"/api/remediation/{action['id']}/toggle", headers=headers)
    assert tog_res.status_code == 200
    assert tog_res.json()["action"]["status"] == "Completed"
    updated_findings = isolated_client.get("/api/findings", headers=headers).json()
    updated = next(f for f in updated_findings if f["id"] == with_url["id"])
    assert updated["status"] == "Resolved"


def test_per_account_demo_mode_isolation_and_dashboard_trend(isolated_client):
    token_a = _register_and_login(isolated_client, "modea@example.invalid", "Mode A")
    token_b = _register_and_login(isolated_client, "modeb@example.invalid", "Mode B")
    headers_a = {"Authorization": f"Bearer {token_a}"}
    headers_b = {"Authorization": f"Bearer {token_b}"}

    assert isolated_client.put("/api/settings/demo-mode", headers=headers_a, json={"mode": "sandbox"}).status_code == 200
    assert isolated_client.get("/api/settings/demo-mode", headers=headers_a).json()["mode"] == "sandbox"
    assert isolated_client.get("/api/settings/demo-mode", headers=headers_b).json()["mode"] == "cached"

    dash = isolated_client.get("/api/dashboard", headers=headers_a).json()
    assert isinstance(dash["trendHistory"], list)
    assert dash["trendHistory"][-1]["label"] == "Live Now"


def test_audit_log_has_no_edit_or_delete_endpoints(isolated_client):
    token = _register_and_login(isolated_client, "audit@example.invalid", "Audit User")
    headers = {"Authorization": f"Bearer {token}"}
    assert isolated_client.put("/api/audit-log", headers=headers, json={}).status_code in (404, 405)
    assert isolated_client.patch("/api/audit-log/1", headers=headers, json={}).status_code in (404, 405)
    assert isolated_client.delete("/api/audit-log/1", headers=headers).status_code in (404, 405)


def test_github_and_breach_connectors_mocked(monkeypatch):
    monkeypatch.setattr("backend.connectors.github_connector.GITHUB_PAT", "")
    monkeypatch.setattr("backend.connectors.breach.HIBP_API_KEY", "")
    assert not GitHubConnector().is_available()
    assert not BreachConnector().is_available()

    # Mocked success for BreachConnector
    monkeypatch.setattr("backend.connectors.breach.HIBP_API_KEY", "fake-hibp-key")

    class FakeClient:
        def __init__(self, handler):
            self._handler = handler

        async def __aenter__(self):
            return self

        async def __aexit__(self, *args):
            return False

        async def get(self, url, **kwargs):
            return self._handler(url)

    def breach_ok(url):
        req = httpx.Request("GET", url)
        return httpx.Response(200, request=req, json=[{
            "Name": "FakeBreach",
            "Title": "FakeBreach",
            "BreachDate": "2024-01-01",
            "DataClasses": ["Email addresses", "Passwords"],
        }])

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient(breach_ok))
    res = asyncio.run(BreachConnector().execute({"email": "fake@example.invalid"}))
    assert res.status == SourceStatus.DONE
    assert len(res.findings) == 1
    assert res.findings[0].severity == "Critical"

    # Rate limit (429) -> quota_reached
    def rate_limited(url):
        req = httpx.Request("GET", url)
        return httpx.Response(429, request=req, text="rate limited")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient(rate_limited))
    monkeypatch.setattr("backend.connectors.breach.CONNECTOR_RETRY_DELAY", 0)
    res_429 = asyncio.run(BreachConnector().execute({"email": "fake@example.invalid"}))
    assert res_429.status == SourceStatus.FAILED

    # Timeout -> FAILED gracefully
    def timed_out(url):
        raise httpx.ReadTimeout("timeout")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient(timed_out))
    res_to = asyncio.run(BreachConnector().execute({"email": "fake@example.invalid"}))
    assert res_to.status == SourceStatus.FAILED

    # Malformed JSON -> FAILED gracefully
    def malformed(url):
        req = httpx.Request("GET", url)
        return httpx.Response(200, request=req, content=b"{bad json")

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient(malformed))
    res_bad = asyncio.run(BreachConnector().execute({"email": "fake@example.invalid"}))
    assert res_bad.status == SourceStatus.FAILED

    # Mocked GitHubConnector success
    monkeypatch.setattr("backend.connectors.github_connector.GITHUB_PAT", "fake-gh-pat")
    monkeypatch.setattr("backend.connectors.github_connector.CONNECTOR_RETRY_DELAY", 0, raising=False)

    def gh_ok(url):
        req = httpx.Request("GET", url)
        if url.endswith("/user"):
            return httpx.Response(200, request=req, json={"name": "Demo Member", "html_url": "https://github.com/demo"})
        if url.endswith("/user/emails"):
            return httpx.Response(200, request=req, json=[{"email": "demo@example.invalid", "visibility": "public"}])
        return httpx.Response(200, request=req, json=[])

    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: FakeClient(gh_ok))
    gh_res = asyncio.run(GitHubConnector().execute({"email": "demo@example.invalid"}))
    assert gh_res.status == SourceStatus.DONE
    assert len(gh_res.findings) >= 2
