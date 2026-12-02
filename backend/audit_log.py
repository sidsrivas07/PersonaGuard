"""
Audit Log – append-only record of all security-sensitive actions.
=================================================================
Entries cover: consent, scans, connector calls, confirmations,
takedown drafts, deletions. API keys and tokens are never logged.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, Optional

from sqlalchemy import Column, DateTime, Integer, String, Text
from sqlalchemy.orm import Session

from backend.database import Base


class AuditLog(Base):
    """Append-only audit trail entry."""
    __tablename__ = "audit_log"

    id = Column(Integer, primary_key=True, index=True)
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    action = Column(String(50), nullable=False)       # e.g. "scan_started", "finding_confirmed"
    actor = Column(String(120), default="user")        # who performed the action
    resource_type = Column(String(50), nullable=True)  # e.g. "finding", "scan", "profile"
    resource_id = Column(String(50), nullable=True)    # ID of the affected resource
    details = Column(Text, nullable=True)              # JSON blob with safe details (no secrets)
    source = Column(String(100), nullable=True)        # connector source if applicable


def log_action(
    db: Session,
    action: str,
    actor: str = "user",
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    details: Optional[str] = None,
    source: Optional[str] = None,
) -> AuditLog:
    """Write an append-only audit entry; surface failures to the caller."""
    try:
        import json
        # Redact known secret patterns from details
        if details:
            for pattern in ("api_key", "token", "secret", "password", "pat"):
                if pattern in details.lower():
                    details = "[REDACTED — contains sensitive key]"
                    break

        entry = AuditLog(
            action=action,
            actor=actor,
            resource_type=resource_type,
            resource_id=str(resource_id) if resource_id else None,
            details=details,
            source=source,
        )
        db.add(entry)
        db.commit()
        return entry
    except Exception:
        db.rollback()
        raise
