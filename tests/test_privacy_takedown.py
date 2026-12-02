import asyncio
import io
import tempfile
from datetime import datetime

import pytest
from fastapi import HTTPException, UploadFile
from starlette.requests import Request
from starlette.datastructures import Headers
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.audit_log import AuditLog
from backend.config import DemoMode, set_demo_mode
from backend.database import Base, Finding, UserProfile, DemoOutboxMessage, RemediationAction, Alert
from backend.main import (detect_face, match_face, takedown_draft, request_takedown,
                          list_outbox, write_outbox, TakedownDraftRequest, TakedownRequest, OutboxWrite,
                          LiveScanRequest, run_live_scan, delete_my_data)


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)()
    session.add(UserProfile(full_name="Demo User", email="demo@example.com", consent_given=True))
    session.add(Finding(id=1, title="Listed address", source="Search", category="Personal details",
                        severity="High", date_found="2026-12-01", recommended_action="Remove",
                        url="https://example.com/listing", masked_value="42 Elm St", status="Open"))
    session.commit()
    yield session
    session.close()
    engine.dispose()


def test_biometric_consent_rejection_is_audited(db):
    with pytest.raises(HTTPException) as exc:
        asyncio.run(detect_face(file=None, consent_given=False, db=db))
    assert exc.value.status_code == 403
    with pytest.raises(HTTPException) as exc:
        asyncio.run(match_face(reference=None, consent_given=False, db=db))
    assert exc.value.status_code == 403
    assert db.query(AuditLog).filter(AuditLog.action == "biometric_consent").count() == 2


def test_takedown_draft_followup_and_outbox(db):
    draft = takedown_draft(1, TakedownDraftRequest(recipient="owner@example.com"), db)
    assert "https://example.com/listing" in draft["body"]
    assert "42 Elm St" in draft["body"]
    assert "DPDP Act 2023" in draft["body"]
    assert "Article 17" in draft["body"]
    action = request_takedown(TakedownRequest(findingId=1, recipient=draft["recipient"],
                                              subject=draft["subject"], body=draft["body"]), db)
    assert action["status"] == "Requested"
    assert (datetime.fromisoformat(action["followUpDate"]) - datetime.fromisoformat(action["requestedAt"])).days == 14
    assert db.query(Alert).count() == 1
    set_demo_mode(DemoMode.CACHED)
    try:
        msg = write_outbox(OutboxWrite(recipient=draft["recipient"], subject=draft["subject"],
                                     body=draft["body"], findingId=1), db)
        assert list_outbox(db)[0]["id"] == msg["id"]
        set_demo_mode(DemoMode.LIVE)
        with pytest.raises(HTTPException) as exc:
            list_outbox(db)
        assert exc.value.status_code == 403
    finally:
        set_demo_mode(DemoMode.HYBRID)


def test_subject_mismatch_and_data_deletion(db, monkeypatch):
    request = Request({"type": "http", "method": "POST", "path": "/api/scans/run-live",
                       "headers": [], "state": {"account_id": 999}})
    with pytest.raises(HTTPException) as exc:
        asyncio.run(run_live_scan(LiveScanRequest(subject={"fullName": "Other Person", "email": "other@example.com"}), request, db))
    assert exc.value.status_code == 403
    db.add(DemoOutboxMessage(recipient="owner@example.com", subject="Draft", body="Body"))
    db.commit()
    monkeypatch.setattr("backend.main.SessionLocal", lambda: db)
    assert delete_my_data(request, db) == {"deleted": True}
    assert db.query(UserProfile).count() == 0
    assert db.query(Finding).count() == 0
    assert db.query(RemediationAction).count() == 0
    assert db.query(DemoOutboxMessage).count() == 0
    assert db.query(AuditLog).count() == 1
    assert db.query(AuditLog).first().action == "data_deleted"


def test_raw_match_upload_is_removed_after_failure(db, tmp_path, monkeypatch):
    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    upload = UploadFile(file=io.BytesIO(b"not an image"), filename="portrait.png",
                        headers=Headers({"content-type": "image/png"}))
    with pytest.raises(HTTPException) as exc:
        asyncio.run(match_face(reference=upload, threshold=0.45, consent_given=True, db=db))
    assert exc.value.status_code == 400
    assert list(tmp_path.iterdir()) == []
    assert db.query(AuditLog).filter(AuditLog.action == "raw_photo_deleted").count() == 1


def test_cached_scan_uses_six_sources_and_preserves_baseline(db):
    request = Request({"type": "http", "method": "POST", "path": "/api/scans/run-live",
                       "headers": [], "state": {"account_id": 999}})
    db.query(Finding).delete()
    db.commit()
    set_demo_mode(DemoMode.CACHED)
    try:
        result = asyncio.run(run_live_scan(LiveScanRequest(subject={"fullName": "Demo User", "email": "demo@example.com"}), request, db))
        assert result["scan"]["sources"] == 6
        assert result["newFindings"] == 27
        assert result["exposureScore"] == 68
        assert db.query(AuditLog).filter(AuditLog.action == "connector_called").count() == 6
    finally:
        set_demo_mode(DemoMode.HYBRID)
