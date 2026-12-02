"""Sandbox fixture and connector checks. Start sandbox.server before running."""

import asyncio
import io
import json
from pathlib import Path

import pytest
from fastapi import UploadFile
from starlette.datastructures import Headers
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.connectors.sandbox import SOURCES, SandboxConnector
from backend.database import Base, Finding, UserProfile, calculate_exposure_score
from backend.classifier import classify
from backend.main import (FindingConfirmation, FindingStatusUpdate, TakedownDraftRequest,
                          confirm_finding, match_face, takedown_draft, update_finding_status)
from backend.config import DemoMode, set_demo_mode
from backend.audit_log import AuditLog  # register audit table


GROUND_TRUTH = json.loads((Path(__file__).parent.parent / "sandbox" / "expected_findings.json").read_text())


@pytest.mark.parametrize("email", GROUND_TRUTH)
def test_sandbox_recall_precision_and_score(email, monkeypatch):
    monkeypatch.setenv("SANDBOX_BASE_URL", "http://localhost:9000")
    actual = []
    statuses = []
    for source in SOURCES:
        result = asyncio.run(SandboxConnector(source).execute({"email": email}))
        statuses.append(result)
        actual.extend(result.findings)
    unique = {finding.url: finding for finding in actual}
    expected = GROUND_TRUTH[email]
    expected_urls = {finding["url"] for finding in expected["findings"]}
    assert set(unique) == expected_urls  # recall and precision
    for item in expected["findings"]:
        found = unique[item["url"]]
        assert found.category == item["category"]
        assert found.severity == item["severity"]
        assert (found.status == "needs_confirmation") == item["needs_confirmation"]
        assert classify(found.title + " " + found.snippet, "Demo Member One").reason
    weights = {"Critical": 7.5, "High": 3, "Medium": 1.5, "Low": 0.5}
    score = int(sum(weights[f.severity] for f in unique.values() if f.status == "Open") + 0.5)
    assert score == expected["expected_exposure_score"]
    if email == "member1@example.invalid":
        assert len(actual) > len(unique)  # repeated directory page is de-duplicated by URL
    assert sum(s.status.value == "failed" for s in statuses) == 4


def test_name_collision_is_review_only():
    item = next(f for f in GROUND_TRUTH["member1@example.invalid"]["findings"] if "collision" in f["url"])
    assert item["needs_confirmation"]
    assert item["url"] != "http://localhost:9000/directory/m1-phone"


def test_score_confirm_then_resolve_and_takedown_draft():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    try:
        profile = UserProfile(full_name="Demo Member One", email="member1@example.invalid", consent_given=True)
        finding = Finding(title="Sandbox name page", source="Sandbox Social", category="Social profile",
                          severity="Low", date_found="2026-12-01", recommended_action="Review",
                          status="needs_confirmation", url="http://localhost:9000/social/m1-name")
        db.add_all([profile, finding])
        db.commit()
        assert calculate_exposure_score(db) == 0
        confirmed = confirm_finding(finding.id, FindingConfirmation(decision="yes"), db)
        assert confirmed["finding"]["status"] == "Open"
        assert confirmed["exposureScore"] == 1
        draft = takedown_draft(finding.id, TakedownDraftRequest(recipient="owner@example.invalid"), db)
        assert finding.url in draft["body"]
        assert draft["recipient"] == "owner@example.invalid"
        resolved = update_finding_status(finding.id, FindingStatusUpdate(status="Resolved"), db)
        assert resolved["exposureScore"] == 0
    finally:
        db.close()
        engine.dispose()


@pytest.mark.skipif(not (Path(__file__).parent.parent / "sandbox/gallery/reference.jpg").exists(),
                    reason="User-provided local face fixture not present")
def test_consented_local_face_fixture(monkeypatch):
    """Opt-in integration check; this loads the local face model when run."""
    if not __import__("os").environ.get("SANDBOX_FACE_E2E"):
        pytest.skip("Set SANDBOX_FACE_E2E=1 to run the face model check")
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(UserProfile(full_name="Face Fixture", email="fixture@example.invalid", consent_given=True))
    db.commit()
    prior = __import__("backend.config", fromlist=["get_demo_mode"]).get_demo_mode()
    set_demo_mode(DemoMode.SANDBOX)
    try:
        portrait = (Path(__file__).parent.parent / "sandbox/gallery/reference.jpg").read_bytes()
        upload = UploadFile(file=io.BytesIO(portrait), filename="reference.jpg",
                            headers=Headers({"content-type": "image/jpeg"}))
        result = asyncio.run(match_face(reference=upload, consent_given=True, db=db))
        assert result["success"]
        assert result["total_candidates"] >= 1
        assert all("similarity" in m for m in result["matches"])
    finally:
        set_demo_mode(prior)
        db.close()
        engine.dispose()
