from backend.classifier import classify


def test_offline_fallback_classifies_combined_fields():
    result = classify("Asha Sharma can be reached at +91 98765 43210", "Asha Sharma", use_spacy=False)
    assert result.severity == "High"
    assert result.confidence > 0
    assert "phone" in result.fields


def test_offline_fallback_detects_sensitive_ids():
    assert classify("PAN ABCDE1234F", use_spacy=False).severity == "Critical"
    assert classify("DOB: 14/08/2004 at 42 Elm Street", use_spacy=False).severity == "Critical"


def test_curated_severity_does_not_store_mismatched_classifier_reason(monkeypatch):
    import asyncio
    from sqlalchemy import create_engine
    from sqlalchemy.orm import sessionmaker
    from sqlalchemy.pool import StaticPool
    from starlette.requests import Request
    from backend.config import DemoMode, set_demo_mode
    from backend.connectors.base import RawFinding
    from backend.database import Base, Finding, UserProfile
    from backend.main import LiveScanRequest, run_live_scan
    from backend.scan_engine import ScanResult

    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    db = sessionmaker(bind=engine)()
    db.add(UserProfile(full_name="Demo User", email="demo@example.com", consent_given=True))
    db.commit()

    async def fake_run_scan(*args, **kwargs):
        return ScanResult(
            scan_id="scan_curated",
            mode="cached",
            total_findings=1,
            total_sources=1,
            sources_cached=1,
            findings=[
                RawFinding(
                    source="Breach database",
                    title="Password hash in a simulated paste dump",
                    category="Breach",
                    severity="Critical",
                    recommended_action="Change passwords",
                    raw_data={"curated": True},
                )
            ],
        )

    monkeypatch.setattr("backend.scan_engine.run_scan", fake_run_scan)
    set_demo_mode(DemoMode.CACHED)
    try:
        req = Request({"type": "http", "method": "POST", "path": "/api/scans/run-live",
                       "headers": [], "state": {"account_id": 1}})
        asyncio.run(run_live_scan(LiveScanRequest(subject={"fullName": "Demo User", "email": "demo@example.com"}), req, db))
        saved = db.query(Finding).first()
        assert saved.severity == "Critical"
        assert "Curated Critical rule" in saved.classification_reason
    finally:
        set_demo_mode(DemoMode.HYBRID)
        db.close()
        engine.dispose()
