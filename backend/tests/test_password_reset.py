from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse
from uuid import uuid4

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select

from main import app
from app.api.routes import auth as auth_routes
from app.db.database import get_db
from app.db.models.user import (
    User,
    PasswordResetToken,
    RefreshToken,
)
from app.services.auth import register_user
from app.services.password import verify_password


@pytest.fixture
def reset_emails(monkeypatch):
    emails = []

    def mock_send_password_reset_email(
        recipient_email: str,
        reset_url: str,
    ) -> str:
        emails.append({
            "recipient_email": recipient_email,
            "reset_url": reset_url,
        })

        return "test-reset-message-id"

    monkeypatch.setattr(
        auth_routes,
        "send_password_reset_email",
        mock_send_password_reset_email,
    )

    return emails


@pytest.fixture
def client(db, monkeypatch, reset_emails):
    def override_get_db():
        yield db

    monkeypatch.setitem(
        app.dependency_overrides,
        get_db,
        override_get_db,
    )

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def create_verified_user(db):
    user, _ = register_user(
        db=db,
        full_name="Ali Arham",
        email="ali@example.com",
        password="QueueLess@Secure123",
    )

    user.is_email_verified = True
    user.email_verified_at = datetime.now(timezone.utc)

    db.commit()
    db.refresh(user)

    return user


def extract_reset_token(email):
    parsed_url = urlparse(email["reset_url"])
    query_params = parse_qs(parsed_url.query)

    return query_params["token"][0]


def request_reset(client):
    return client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "ali@example.com"},
    )


def test_forgot_password_sends_reset_email(
    client,
    db,
    reset_emails,
):
    user = create_verified_user(db)

    response = request_reset(client)

    assert response.status_code == 200
    assert "If an active, verified account exists" in (
        response.json()["message"]
    )

    assert len(reset_emails) == 1
    assert reset_emails[0]["recipient_email"] == user.email

    parsed_url = urlparse(reset_emails[0]["reset_url"])

    assert parsed_url.path == "/reset-password"
    assert extract_reset_token(reset_emails[0])


def test_forgot_password_does_not_reveal_unknown_email(
    client,
    reset_emails,
):
    response = client.post(
        "/api/v1/auth/forgot-password",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == 200
    assert "If an active, verified account exists" in (
        response.json()["message"]
    )

    assert reset_emails == []


def test_forgot_password_respects_resend_cooldown(
    client,
    db,
    reset_emails,
):
    create_verified_user(db)

    first_response = request_reset(client)
    second_response = request_reset(client)

    assert first_response.status_code == 200
    assert second_response.status_code == 200
    assert len(reset_emails) == 1


def test_reset_password_successfully(
    client,
    db,
    reset_emails,
):
    user = create_verified_user(db)

    old_token = RefreshToken(
        user_id=user.id,
        family_id=uuid4(),
        token_hash="a" * 64,
        expires_at=datetime.now(timezone.utc) + timedelta(days=7),
    )

    db.add(old_token)
    db.commit()

    response = request_reset(client)

    assert response.status_code == 200

    reset_token = extract_reset_token(reset_emails[0])

    reset_response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "QueueLess@NewPassword123",
        },
    )

    assert reset_response.status_code == 200

    db.refresh(user)
    db.refresh(old_token)

    assert verify_password(
        "QueueLess@NewPassword123",
        user.password_hash,
    )

    assert user.token_version == 1
    assert old_token.revoked_at is not None


def test_reset_token_can_only_be_used_once(
    client,
    db,
    reset_emails,
):
    create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    payload = {
        "token": reset_token,
        "password": "QueueLess@NewPassword123",
    }

    first_response = client.post(
        "/api/v1/auth/reset-password",
        json=payload,
    )

    second_response = client.post(
        "/api/v1/auth/reset-password",
        json=payload,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 400


def test_reset_password_rejects_invalid_token(client):
    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": "x" * 43,
            "password": "QueueLess@NewPassword123",
        },
    )

    assert response.status_code == 400


def test_reset_password_rejects_expired_token(
    client,
    db,
    reset_emails,
):
    user = create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    stored_token = db.scalar(
        select(PasswordResetToken).where(
            PasswordResetToken.user_id == user.id
        )
    )

    assert stored_token is not None

    stored_token.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    db.commit()

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "QueueLess@NewPassword123",
        },
    )

    assert response.status_code == 400


def test_reset_password_rejects_password_shorter_than_8_characters(
    client,
    db,
    reset_emails,
):
    create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "Short1@",
        },
    )

    assert response.status_code == 422


def test_reset_password_rejects_password_without_number(
    client,
    db,
    reset_emails,
):
    create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "QueueLess@Password",
        },
    )

    assert response.status_code == 422


def test_reset_password_rejects_password_without_special_character(
    client,
    db,
    reset_emails,
):
    create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "QueueLessPassword123",
        },
    )

    assert response.status_code == 422


def test_reset_password_rejects_same_password(
    client,
    db,
    reset_emails,
):
    user = create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "QueueLess@Secure123",
        },
    )

    assert response.status_code == 422

    db.refresh(user)

    assert verify_password(
        "QueueLess@Secure123",
        user.password_hash,
    )


def test_reset_password_accepts_valid_8_character_password(
    client,
    db,
    reset_emails,
):
    user = create_verified_user(db)
    request_reset(client)

    reset_token = extract_reset_token(reset_emails[0])

    response = client.post(
        "/api/v1/auth/reset-password",
        json={
            "token": reset_token,
            "password": "Abcdef1@",
        },
    )

    assert response.status_code == 200

    db.refresh(user)

    assert verify_password(
        "Abcdef1@",
        user.password_hash,
    )