"""Local account authentication with bcrypt and short-lived signed JWTs."""

import os
import time
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt
from fastapi import HTTPException
from jwt import InvalidTokenError

from backend.database import Account, SessionLocal, UserProfile, account_session, init_db


TOKEN_MINUTES = 30


def _secret() -> str:
    secret = os.environ.get("JWT_SECRET", "")
    if len(secret) < 32:
        raise HTTPException(status_code=503, detail="JWT_SECRET must be set to at least 32 characters.")
    return secret


def hash_password(password: str) -> str:
    raw = password.encode("utf-8")
    if not 12 <= len(raw) <= 72:
        raise HTTPException(status_code=422, detail="Password must be 12–72 UTF-8 bytes.")
    return bcrypt.hashpw(raw, bcrypt.gensalt()).decode("ascii")


def verify_password(password: str, encoded: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), encoded.encode("ascii"))
    except (ValueError, UnicodeError):
        return False


def token_for(account: Account) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(account.id), "iat": now, "exp": now + timedelta(minutes=TOKEN_MINUTES)},
                      _secret(), algorithm="HS256")


def account_from_token(token: str) -> Account:
    try:
        payload = jwt.decode(token, _secret(), algorithms=["HS256"])
        account_id = int(payload["sub"])
    except (InvalidTokenError, KeyError, TypeError, ValueError):
        raise HTTPException(status_code=401, detail="Invalid or expired token.")
    db = SessionLocal()
    try:
        account = db.query(Account).filter(Account.id == account_id).first()
        if account is None:
            raise HTTPException(status_code=401, detail="Account no longer exists.")
        db.expunge(account)
        return account
    finally:
        db.close()


def create_account(email: str, full_name: str, password: str, baseline: bool = False) -> Account:
    email = email.strip().lower()
    full_name = full_name.strip()
    if "@" not in email or len(email) > 120 or not full_name or len(full_name) > 120:
        raise HTTPException(status_code=422, detail="Valid name and email are required.")
    password_hash = hash_password(password)
    db = SessionLocal()
    try:
        if db.query(Account).filter(Account.email == email).first():
            raise HTTPException(status_code=409, detail="Email already registered.")
        account = Account(email=email, full_name=full_name, password_hash=password_hash)
        db.add(account)
        db.commit()
        db.refresh(account)
        account_id = account.id
        db.expunge(account)
    finally:
        db.close()
    account_engine, factory = account_session(account_id)
    init_db(account_engine, factory, seed_baseline=baseline)
    user_db = factory()
    try:
        profile = user_db.query(UserProfile).first()
        if profile is None:
            profile = UserProfile()
            user_db.add(profile)
        profile.full_name = full_name
        profile.email = email
        profile.phone = ""
        profile.handles_json = "{}"
        profile.consent_given = False
        user_db.commit()
    finally:
        user_db.close()
        account_engine.dispose()
    return account


_login_attempts: dict[str, list[float]] = {}


def check_login_rate(key: str):
    now = time.monotonic()
    attempts = [t for t in _login_attempts.get(key, []) if now - t < 900]
    if len(attempts) >= 5:
        raise HTTPException(status_code=429, detail="Too many login attempts. Try again later.")
    attempts.append(now)
    _login_attempts[key] = attempts


def clear_login_rate(key: str):
    _login_attempts.pop(key, None)
