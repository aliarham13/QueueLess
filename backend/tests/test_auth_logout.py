
from datetime import datetime, timezone

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.database import get_db
from app.db.models.user import (
    User,
    RefreshToken,
    BlacklistedToken,
)
from app.services.auth import (
    _hash_token,
    login_user,
)
from app.services.password import hash_password
from main import app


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


def create_user(db):
    user = User(
        full_name="Logout Test User",
        email="logout@example.com",
        password_hash=hash_password("QueueLess@Secure123"),
        is_email_verified=True,
        is_active=True,
        email_verified_at=datetime.now(timezone.utc),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def create_login_session(db, email):
    return login_user(
        db=db,
        email=email,
        password="QueueLess@Secure123",
    )


def test_logout_revokes_only_current_session(client, db):
    user = create_user(db)

    _, access_token_1, refresh_token_1 = create_login_session(
        db,
        user.email,
    )

    _, access_token_2, refresh_token_2 = create_login_session(
        db,
        user.email,
    )

    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token_1}",
        },
    )

    assert response.status_code == 200
    assert "logged out successfully" in response.json()["message"].lower()

    # The first session must no longer authenticate.
    first_session_response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token_1}",
        },
    )

    assert first_session_response.status_code == 401

    # The second session must remain active.
    second_session_response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token_2}",
        },
    )

    assert second_session_response.status_code == 200

    first_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(refresh_token_1)
        )
    )

    second_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(refresh_token_2)
        )
    )

    assert first_record.revoked_at is not None
    assert second_record.revoked_at is None

    blacklisted_token = db.scalar(
        select(BlacklistedToken).where(
            BlacklistedToken.user_id == user.id
        )
    )

    assert blacklisted_token is not None


def test_logout_clears_refresh_cookie(client, db):
    user = create_user(db)

    _, access_token, _ = create_login_session(
        db,
        user.email,
    )

    response = client.post(
        "/api/v1/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    set_cookie = response.headers.get("set-cookie", "").lower()

    assert "queueless_refresh_token=" in set_cookie
    assert "max-age=0" in set_cookie


def test_logout_rejects_missing_access_token(client):
    response = client.post("/api/v1/auth/logout")

    assert response.status_code == 401


def test_logout_all_revokes_every_session(client, db):
    user = create_user(db)

    _, access_token_1, refresh_token_1 = create_login_session(
        db,
        user.email,
    )

    _, access_token_2, refresh_token_2 = create_login_session(
        db,
        user.email,
    )

    response = client.post(
        "/api/v1/auth/logout-all",
        headers={
            "Authorization": f"Bearer {access_token_1}",
        },
    )

    assert response.status_code == 200
    assert "all devices" in response.json()["message"].lower()

    # Both previously issued access tokens must be invalid.
    first_response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token_1}",
        },
    )

    second_response = client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {access_token_2}",
        },
    )

    assert first_response.status_code == 401
    assert second_response.status_code == 401

    db.refresh(user)

    assert user.token_version == 1

    first_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(refresh_token_1)
        )
    )

    second_record = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == _hash_token(refresh_token_2)
        )
    )

    assert first_record.revoked_at is not None
    assert second_record.revoked_at is not None


def test_logout_all_rejects_missing_access_token(client):
    response = client.post("/api/v1/auth/logout-all")

    assert response.status_code == 401


def test_logout_all_clears_refresh_cookie(client, db):
    user = create_user(db)

    _, access_token, _ = create_login_session(
        db,
        user.email,
    )

    response = client.post(
        "/api/v1/auth/logout-all",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    set_cookie = response.headers.get("set-cookie", "").lower()

    assert "queueless_refresh_token=" in set_cookie
    assert "max-age=0" in set_cookie
