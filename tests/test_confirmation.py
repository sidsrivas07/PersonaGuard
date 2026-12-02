from datetime import date

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from backend.database import Base, Finding, calculate_exposure_score, get_db
from backend.main import FindingConfirmation, confirm_finding
from backend.audit_log import AuditLog  # register audit table


def test_confirmation_decisions_and_score():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    session = sessionmaker(bind=engine)

    try:
        db = session()
        for i in range(1, 4):
            db.add(Finding(id=i, title=f"Result {i}", source="Search", category="Personal details",
                           severity="High", date_found=str(date.today()), recommended_action="Review",
                           status="needs_confirmation"))
        db.commit()
        assert calculate_exposure_score(db) == 0
        db.close()

        db = session()
        assert confirm_finding(1, FindingConfirmation(decision="yes"), db)["exposureScore"] == 3
        assert confirm_finding(2, FindingConfirmation(decision="no"), db)["finding"]["status"] == "Resolved"
        result = confirm_finding(3, FindingConfirmation(decision="not_sure"), db)
        assert result["finding"]["status"] == "needs_confirmation"
        assert result["exposureScore"] == 3
        assert {e.action for e in db.query(AuditLog)} >= {
            "finding_confirmed", "finding_dismissed", "finding_confirmation_deferred"
        }
        db.close()
    finally:
        engine.dispose()
