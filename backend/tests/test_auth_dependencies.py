
from datetime import datetime, timezone
from uuid import UUID

import jwt
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select, update

from app.db.database import get_db
from app.db.models.user import (
    User,
    BlacklistedToken,
    RefreshToken,
)
from app.services.auth import login_user
from app.services.password import hash_password
from main import app
from settings import settings


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def create_authenticated_user(db):
    user = User(
        full_name="Authenticated User",
        email="authenticated@example.com",
        password_hash=hash_password("QueueLess@Secure123"),
        is_email_verified=True,
        is_active=True,
        email_verified_at=datetime.now(timezone.utc),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    _, access_token, _ = login_user(
        db=db,
        email=user.email,
        password="QueueLess@Secure123",
    )

    return user, access_token


def test_me_returns_authenticated_user(client, db):
    user, access_token = create_authenticated_user(db)

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["id"] == str(user.id)
    assert data["full_name"] == user.full_name
    assert data["email"] == user.email
    assert data["is_email_verified"] is True


def test_me_rejects_missing_access_token(client):
    response = client.get("/api/v1/auth/me")

    assert response.status_code == 401


def test_me_rejects_invalid_access_token(client):
    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": "Bearer invalid-token",
        },
    )

    assert response.status_code == 401


def test_me_rejects_old_token_version(client, db):
    user, access_token = create_authenticated_user(db)

    user.token_version += 1
    db.commit()

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 401


def test_me_rejects_blacklisted_access_token(client, db):
    user, access_token = create_authenticated_user(db)

    payload = jwt.decode(
        access_token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )

    blacklisted_token = BlacklistedToken(
        jti=UUID(payload["jti"]),
        user_id=user.id,
        expires_at=datetime.fromtimestamp(
            payload["exp"],
            tz=timezone.utc,
        ),
    )

    db.add(blacklisted_token)
    db.commit()

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 401


def test_me_rejects_revoked_refresh_token_family(client, db):
    user, access_token = create_authenticated_user(db)

    payload = jwt.decode(
        access_token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )

    db.execute(
        update(RefreshToken)
        .where(
            RefreshToken.family_id == UUID(payload["family_id"])
        )
        .values(revoked_at=datetime.now(timezone.utc))
    )
    db.commit()

    response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 401
