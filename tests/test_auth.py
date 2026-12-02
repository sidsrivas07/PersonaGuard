"""Authentication contract tests. Run only when the user chooses to verify."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from backend import auth
from backend.database import Account, Base, UserProfile
from backend.main import app


@pytest.fixture
def client(monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'account.db'}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine)
    db = factory()
    db.add(UserProfile(full_name="Demo Member One", email="member1@example.invalid", consent_given=True))
    db.commit()
    db.close()
    monkeypatch.setattr("backend.database.account_session", lambda account_id: (engine, factory))
    monkeypatch.setattr(auth, "account_from_token", lambda token: SimpleNamespace(id=1) if token == "valid" else (_ for _ in ()).throw(
        __import__("fastapi").HTTPException(status_code=401, detail="Invalid token.")))
    yield TestClient(app)
    engine.dispose()


def test_private_route_requires_token(client):
    assert client.get("/api/profile").status_code == 401


def test_bad_token_rejected(client):
    assert client.get("/api/profile", headers={"Authorization": "Bearer bad"}).status_code == 401


def test_valid_token_reads_own_profile(client):
    response = client.get("/api/profile", headers={"Authorization": "Bearer valid"})
    assert response.status_code == 200
    assert response.json()["email"] == "member1@example.invalid"


def test_wrong_subject_returns_403(client):
    response = client.post("/api/scans/run", headers={"Authorization": "Bearer valid"},
                           json={"subject": {"fullName": "Someone Else", "email": "else@example.invalid"}})
    assert response.status_code == 403


def test_bcrypt_hash_is_not_plaintext():
    password = "DemoPassword123!"
    encoded = auth.hash_password(password)
    assert encoded != password
    assert encoded.startswith("$2")
    assert auth.verify_password(password, encoded)
    assert not auth.verify_password("WrongPassword123!", encoded)


def test_expired_token_rejected(monkeypatch):
    secret = "test-secret-32-characters-long-12345"
    monkeypatch.setenv("JWT_SECRET", secret)
    expired = jwt.encode({"sub": "1", "exp": datetime.now(timezone.utc) - timedelta(seconds=1)},
                         secret, algorithm="HS256")
    with pytest.raises(__import__("fastapi").HTTPException) as caught:
        auth.account_from_token(expired)
    assert caught.value.status_code == 401
