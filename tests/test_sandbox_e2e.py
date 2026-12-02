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
                          candidate_files, candidate_name, confirm_finding, get_candidate_image,
                          match_face, takedown_draft, update_finding_status)
from backend.config import DemoMode, set_demo_mode
from backend.audit_log import AuditLog  # register audit table


ALL_EXPECTATIONS = json.loads((Path(__file__).parent.parent / "sandbox" / "expected_findings.json").read_text())
GROUND_TRUTH = {email: expected for email, expected in ALL_EXPECTATIONS.items() if "@" in email}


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


@pytest.mark.skipif(not (Path(__file__).parent.parent / "sandbox/gallery/candidates/ranbir_01.jpg").exists(),
                    reason="User-provided local face fixture not present")
def test_consented_local_face_fixture(monkeypatch, tmp_path):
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
        import tempfile
        monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
        portrait = (Path(__file__).parent.parent / "sandbox/gallery/candidates/ranbir_01.jpg").read_bytes()
        upload = UploadFile(file=io.BytesIO(portrait), filename="reference.jpg",
                            headers=Headers({"content-type": "image/jpeg"}))
        result = asyncio.run(match_face(reference=upload, consent_given=True, db=db))
        assert result["success"]
        assert result["total_candidates"] >= 1
        assert result["positive_matches"] >= 3
        assert all("similarity" in m for m in result["matches"])
        assert all(m["finding_id"] is not None for m in result["matches"] if m["is_match"])
        assert all(f.status == "needs_confirmation" for f in db.query(Finding).all())
        assert list(tmp_path.iterdir()) == []
    finally:
        set_demo_mode(prior)
        db.close()
        engine.dispose()


@pytest.mark.skipif(not (Path(__file__).parent.parent / "sandbox/gallery/candidates/ranbir_01.jpg").exists(),
                    reason="Local gallery photos are gitignored")
def test_gallery_true_matches_and_cross_person_decoys():
    """Run local InsightFace on every curated portrait; threshold is not tuned by this test."""
    from face_matching import FaceMatchConfig, FaceMatchPipeline
    from sandbox.fixtures import gallery_images

    root = Path(__file__).parent.parent / "sandbox/gallery"
    all_candidates = [root / item["file"] for item in gallery_images() if item["role"] == "portrait"]
    assert len(all_candidates) == 10
    assert all(path.is_file() for path in all_candidates)
    expected = ALL_EXPECTATIONS["face_gallery"]
    pipeline = FaceMatchPipeline(FaceMatchConfig(similarity_threshold=expected["threshold"]))
    for subject, spec in expected["reference_and_true_matches"].items():
        result = pipeline.match_against_candidates(str(root / spec["reference"]),
                                                    [str(path) for path in all_candidates])
        for match in result.matches:
            filename = Path(match.candidate_image_path).name
            assert match.num_faces_detected == 1, (subject, filename)
            if filename in spec["true_matches"]:
                assert match.is_match, (subject, filename, match.similarity_score)
            elif filename != Path(spec["reference"]).name:
                assert not match.is_match, (subject, filename, match.similarity_score)


@pytest.mark.skipif(not (Path(__file__).parent.parent / "sandbox/gallery/groups/ranbir_unknown-2.jpg").exists(),
                    reason="Local gallery photos are gitignored")
def test_group_photos_are_scan_candidates(monkeypatch):
    from fastapi import HTTPException
    from sandbox.fixtures import gallery_images

    root = Path(__file__).parent.parent / "sandbox/gallery"
    expected = {item["file"] for item in gallery_images() if item["role"] in ("portrait", "group")}
    paths = candidate_files(DemoMode.SANDBOX)
    assert {candidate_name(path, DemoMode.SANDBOX) for path in paths} == expected
    assert len(paths) == 35

    monkeypatch.setattr("backend.main.get_account_demo_mode", lambda db: DemoMode.SANDBOX)
    response = get_candidate_image("groups/ranbir_unknown-2.jpg", None)
    assert response.path == str(root / "groups/ranbir_unknown-2.jpg")
    with pytest.raises(HTTPException) as exc:
        get_candidate_image("../reference.jpg", None)
    assert exc.value.status_code == 404
