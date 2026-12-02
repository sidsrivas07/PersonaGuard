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
    subject = f"Request to review and remove my personal data at {finding.url}"
    body = (f"Hello,\n\nI am {profile.full_name} ({profile.email}). The page at {finding.url} "
            f"appears to expose my information: {finding.masked_value or finding.title}. "
            "Please review it and remove my personal data where applicable. "
            f"Please respond by {deadline} and tell me if you need to verify my identity.\n\n"
            f"Thank you,\n{profile.full_name}")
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
