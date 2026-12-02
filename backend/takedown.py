"""User-directed removal drafts and an offline outbox."""

from abc import ABC, abstractmethod
from datetime import date, timedelta
from email.utils import parseaddr

from backend.database import DemoOutboxMessage


def validate_recipient(recipient: str) -> str:
    address = parseaddr(recipient or "")[1]
    if address != recipient or "@" not in address or len(address) > 254:
        raise ValueError("Enter the recipient's email address.")
    return address


def generate_takedown_draft(finding, profile, recipient: str):
    recipient = validate_recipient(recipient)
    if not finding.url:
        raise ValueError("This finding has no exact URL to request removal from.")
    deadline = (date.today() + timedelta(days=14)).isoformat()
    subject = f"Erasure Request (DPDP Act 2023 / GDPR Art. 17) — {finding.url}"
    body = (
        f"Hello,\n\n"
        f"I am {profile.full_name} ({profile.email}). The page at {finding.url} "
        f"appears to expose my personal data: {finding.masked_value or finding.title}.\n\n"
        f"Pursuant to my right to erasure and correction under India's Digital Personal Data "
        f"Protection Act, 2023 (DPDP Act 2023) and my right to erasure under Article 17 of the "
        f"General Data Protection Regulation (GDPR), I request that you erase and/or de-index "
        f"this personal data without undue delay.\n\n"
        f"Please respond by {deadline} (within 14 days) confirming removal, or let me know if "
        f"you require identity verification.\n\n"
        f"Thank you,\n{profile.full_name}"
    )
    return {"recipient": recipient, "subject": subject, "body": body,
            "findingId": finding.id, "deadline": deadline}


class EmailSender(ABC):
    @abstractmethod
    def send(self, db, recipient: str, subject: str, body: str, finding_id=None):
        pass


class DemoOutboxSender(EmailSender):
    def send(self, db, recipient: str, subject: str, body: str, finding_id=None):
        recipient = validate_recipient(recipient)
        existing = db.query(DemoOutboxMessage).filter(
            DemoOutboxMessage.recipient == recipient, DemoOutboxMessage.subject == subject,
            DemoOutboxMessage.body == body, DemoOutboxMessage.finding_id == finding_id).first()
        if existing:
            return existing
        message = DemoOutboxMessage(recipient=recipient, subject=subject,
                                    body=body, finding_id=finding_id)
        db.add(message)
        db.commit()
        db.refresh(message)
        return message
