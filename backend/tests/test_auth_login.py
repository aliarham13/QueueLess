
import hashlib
from datetime import datetime, timezone

import jwt
import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.db.database import get_db
from app.db.models.user import User, RefreshToken
from app.services.auth import (
    EmailNotVerifiedError,
    InactiveUserError,
    InvalidCredentialsError,
    login_user,
)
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


def create_user(
    db,
    email="login@example.com",
    password="QueueLess@Secure123",
    is_email_verified=True,
    is_active=True,
):
    user = User(
        full_name="Login Test User",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=is_email_verified,
        is_active=is_active,
        email_verified_at=(
            datetime.now(timezone.utc)
            if is_email_verified
            else None
        ),
    )

    db.add(user)
    db.commit()
    db.refresh(user)

    return user


def test_login_user_successfully(db):
    user = create_user(db)

    authenticated_user, access_token, refresh_token = login_user(
        db=db,
        email=user.email,
        password="QueueLess@Secure123",
    )

    assert authenticated_user.id == user.id
    assert authenticated_user.email == user.email

    assert isinstance(access_token, str)
    assert isinstance(refresh_token, str)

    assert len(refresh_token) > 50


def test_login_creates_valid_access_token(db):
    user = create_user(db)

    _, access_token, _ = login_user(
        db=db,
        email=user.email,
        password="QueueLess@Secure123",
    )

    payload = jwt.decode(
        access_token,
        settings.jwt_secret_key,
        algorithms=[settings.jwt_algorithm],
    )

    assert payload["sub"] == str(user.id)
    assert payload["type"] == "access"
    assert payload["jti"]
    assert payload["family_id"]
    assert payload["exp"] > payload["iat"]

    assert (
        payload["exp"] - payload["iat"]
        == settings.access_token_expire_minutes * 60
    )


def test_login_stores_only_hashed_refresh_token(db):
    user = create_user(db)

    _, _, refresh_token = login_user(
        db=db,
        email=user.email,
        password="QueueLess@Secure123",
    )

    token_hash = hashlib.sha256(
        refresh_token.encode("utf-8")
    ).hexdigest()

    stored_token = db.scalar(
        select(RefreshToken).where(
            RefreshToken.token_hash == token_hash
        )
    )

    assert stored_token is not None
    assert stored_token.user_id == user.id
    assert stored_token.token_hash != refresh_token
    assert stored_token.used_at is None
    assert stored_token.revoked_at is None


def test_login_rejects_unknown_email(db):
    with pytest.raises(InvalidCredentialsError):
        login_user(
            db=db,
            email="unknown@example.com",
            password="QueueLess@Secure123",
        )


def test_login_rejects_incorrect_password(db):
    user = create_user(db)

    with pytest.raises(InvalidCredentialsError):
        login_user(
            db=db,
            email=user.email,
            password="WrongPassword@123",
        )


def test_login_rejects_unverified_user(db):
    user = create_user(
        db,
        is_email_verified=False,
    )

    with pytest.raises(EmailNotVerifiedError):
        login_user(
            db=db,
            email=user.email,
            password="QueueLess@Secure123",
        )

    token_count = db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id
        )
    )

    assert token_count is None


def test_login_rejects_inactive_user(db):
    user = create_user(
        db,
        is_active=False,
    )

    with pytest.raises(InactiveUserError):
        login_user(
            db=db,
            email=user.email,
            password="QueueLess@Secure123",
        )

    token_count = db.scalar(
        select(RefreshToken).where(
            RefreshToken.user_id == user.id
        )
    )

    assert token_count is None


def test_login_endpoint_sets_httponly_refresh_cookie(
    client,
    db,
):
    user = create_user(db)

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "QueueLess@Secure123",
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 200

    data = response.json()

    assert data["access_token"]
    assert data["token_type"] == "bearer"
    assert data["expires_in"] == (
        settings.access_token_expire_minutes * 60
    )

    assert data["user"]["id"] == str(user.id)
    assert data["user"]["email"] == user.email
    assert data["user"]["is_email_verified"] is True

    assert "refresh_token" not in data

    set_cookie = response.headers.get("set-cookie", "").lower()

    assert "queueless_refresh_token=" in set_cookie
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie


def test_login_endpoint_rejects_invalid_credentials(
    client,
    db,
):
    user = create_user(db)

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "WrongPassword@123",
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == "Invalid email or password."


def test_login_endpoint_rejects_unverified_user(
    client,
    db,
):
    user = create_user(
        db,
        is_email_verified=False,
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "QueueLess@Secure123",
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 403
    assert "verify your email" in response.json()["detail"].lower()


def test_login_endpoint_rejects_inactive_user(
    client,
    db,
):
    user = create_user(
        db,
        is_active=False,
    )

    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": user.email,
            "password": "QueueLess@Secure123",
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 403
    assert "inactive" in response.json()["detail"].lower()
