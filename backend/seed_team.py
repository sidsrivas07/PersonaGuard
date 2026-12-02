"""Create three fake local demo accounts with isolated cached baselines."""

from __future__ import annotations

import argparse
import os

from backend.auth import create_account, hash_password
from backend.audit_log import AuditLog
from backend.database import (Account, Alert, Base, DemoOutboxMessage, DismissedResult,
                              Finding, RemediationAction, ScanRecord, SessionLocal,
                              UserProfile, account_session, init_db)
from sandbox.fixtures import PERSONAS


TEAM_PROFILES = {
    1: {"full_name": "Demo Member One", "email": "member1@example.invalid"},
    2: {"full_name": "Demo Member Two", "email": "member2@example.invalid"},
    3: {"full_name": "Demo Member Three", "email": "member3@example.invalid"},
}
SANDBOX_ONLY = {
    4: {"full_name": "Zero Exposure", "email": "zero@example.invalid"},
    5: {"full_name": "Demo Member One", "email": "collision@example.invalid"},
}
DEMO_PASSWORD = "PersonaGuard-Demo-2026!"


def seed(member: int | None = None, reset: bool = False, sandbox: bool = False):
    """Seed selected member or all three; reset only demo account data."""
    init_db(seed_baseline=False)
    members = [member] if member else list(TEAM_PROFILES) + (list(SANDBOX_ONLY) if sandbox else [])
    for number in members:
        info = (TEAM_PROFILES | SANDBOX_ONLY)[number]
        registry = SessionLocal()
        try:
            account = registry.query(Account).filter(Account.email == info["email"]).first()
            if account is None:
                registry.close()
                create_account(info["email"], info["full_name"], DEMO_PASSWORD, baseline=True)
                registry = SessionLocal()
                account = registry.query(Account).filter(Account.email == info["email"]).first()
            elif reset:
                account.password_hash = hash_password(DEMO_PASSWORD)
                registry.commit()
            account_id = account.id
        finally:
            registry.close()
        account_engine, factory = account_session(account_id)
        if reset:
            Base.metadata.drop_all(bind=account_engine)
        init_db(account_engine, factory, seed_baseline=True)
        user_db = factory()
        try:
            profile = user_db.query(UserProfile).first()
            profile.full_name = info["full_name"]
            profile.email = info["email"]
            profile.phone = ""
            profile.city = PERSONAS[info["email"]]["city"] if sandbox else ""
            profile.handles_json = "{}"
            profile.consent_given = False
            if sandbox:
                for model in (AuditLog, DemoOutboxMessage, DismissedResult, Alert,
                              RemediationAction, ScanRecord, Finding):
                    user_db.query(model).delete(synchronize_session=False)
            user_db.commit()
        finally:
            user_db.close()
            account_engine.dispose()
    return len(members)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed fake local demo accounts")
    parser.add_argument("--member", type=int, choices=TEAM_PROFILES | SANDBOX_ONLY)
    parser.add_argument("--reset", action="store_true", help="Reset selected demo accounts to the 68/27 cached baseline")
    parser.add_argument("--sandbox", action="store_true", help="Load five fake personas with empty findings for sandbox scans")
    args = parser.parse_args()
    if len(os.environ.get("JWT_SECRET", "")) < 32:
        parser.error("Set JWT_SECRET to at least 32 characters before seeding")
    print(f"Seeded {seed(args.member, args.reset, args.sandbox)} fake demo account(s)")
