
from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

import pytest

from fastapi.testclient import TestClient
from sqlalchemy import select

from main import app
from app.api.routes import auth as auth_routes
from app.db.database import get_db
from app.db.models.user import User, EmailVerificationToken
from app.services.email import EmailDeliveryError


@pytest.fixture
def sent_emails(monkeypatch):
    emails = []

    def mock_send_verification_email(
        recipient_email: str,
        verification_url: str,
    ) -> str:
        emails.append({
            "recipient_email": recipient_email,
            "verification_url": verification_url,
        })

        return "test-message-id"

    monkeypatch.setattr(
        auth_routes,
        "send_verification_email",
        mock_send_verification_email,
    )

    return emails


@pytest.fixture
def client(db, monkeypatch, sent_emails):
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


def register_test_user(client):
    return client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ali Arham",
            "email": "ali@example.com",
            "password": "QueueLess@Secure123",
        },
    )


def extract_token(email):
    parsed_url = urlparse(email["verification_url"])
    query_params = parse_qs(parsed_url.query)

    return query_params["token"][0]


def test_registration_endpoint_success(client, sent_emails):
    response = register_test_user(client)

    assert response.status_code == 201

    data = response.json()

    assert "Account created successfully" in data["message"]
    assert "Please check your email" in data["message"]

    assert "verification_token" not in data
    assert "password_hash" not in data

    assert len(sent_emails) == 1

    email = sent_emails[0]

    assert email["recipient_email"] == "ali@example.com"

    parsed_url = urlparse(email["verification_url"])

    assert parsed_url.scheme == "http"
    assert parsed_url.netloc == "localhost:3000"
    assert parsed_url.path == "/verify"

    assert extract_token(email)


def test_registration_endpoint_rejects_duplicate_email(
    client,
    sent_emails,
):
    first_response = register_test_user(client)
    second_response = register_test_user(client)

    assert first_response.status_code == 201
    assert second_response.status_code == 409

    assert (
        second_response.json()["detail"]
        == "An account with this email already exists."
    )

    assert len(sent_emails) == 1

def test_registration_endpoint_rejects_invalid_full_name(
    client,
    monkeypatch,
):
    def mock_invalid_full_name(**kwargs):
        raise auth_routes.InvalidFullNameError(
            "Full name is invalid."
        )

    monkeypatch.setattr(
        auth_routes,
        "register_user",
        mock_invalid_full_name,
    )

    response = register_test_user(client)

    assert response.status_code == 422
    assert response.json()["detail"] == "Full name is invalid."

def test_registration_endpoint_handles_email_delivery_failure(
    client,
    db,
    monkeypatch,
):
    def mock_email_failure(
        recipient_email: str,
        verification_url: str,
    ):
        raise EmailDeliveryError(
            "Unable to send the verification email."
        )

    monkeypatch.setattr(
        auth_routes,
        "send_verification_email",
        mock_email_failure,
    )

    response = register_test_user(client)

    assert response.status_code == 502

    assert (
        response.json()["detail"]
        == (
            "Your account was created, but we couldn't send "
            "the verification email. Please request another "
            "verification email."
        )
    )

    user = db.scalar(
        select(User).where(User.email == "ali@example.com")
    )

    assert user is not None
    assert user.is_email_verified is False


def test_verify_email_successfully(client, db, sent_emails):
    registration_response = register_test_user(client)

    assert registration_response.status_code == 201

    token = extract_token(sent_emails[0])

    response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )

    assert response.status_code == 200

    assert response.json()["message"] == (
        "Email address verified successfully. You can now log in."
    )

    user = db.scalar(
        select(User).where(User.email == "ali@example.com")
    )

    assert user is not None
    assert user.is_email_verified is True
    assert user.email_verified_at is not None


def test_verification_token_can_only_be_used_once(
    client,
    sent_emails,
):
    register_test_user(client)

    token = extract_token(sent_emails[0])

    first_response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )

    second_response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 400


def test_verification_rejects_invalid_token(client):
    response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": "x" * 32},
    )

    assert response.status_code == 400


def test_verification_rejects_expired_token(
    client,
    db,
    sent_emails,
):
    register_test_user(client)

    token = extract_token(sent_emails[0])

    email_token = db.scalar(
        select(EmailVerificationToken)
        .where(EmailVerificationToken.user_id == (
            db.scalar(
                select(User.id).where(User.email == "ali@example.com")
            )
        ))
    )

    assert email_token is not None

    email_token.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    db.commit()

    response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )

    assert response.status_code == 400


def test_resend_verification_email(
    client,
    db,
    sent_emails,
):
    register_test_user(client)

    original_token = extract_token(sent_emails[0])

    email_token = db.scalar(
        select(EmailVerificationToken)
        .where(EmailVerificationToken.token_hash.is_not(None))
        .order_by(EmailVerificationToken.created_at.desc())
    )

    assert email_token is not None

    # Simulate the passage of the resend cooldown.
    email_token.created_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )

    db.commit()

    response = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "ali@example.com"},
    )

    assert response.status_code == 200
    assert len(sent_emails) == 2

    new_token = extract_token(sent_emails[1])

    assert new_token != original_token

    # The old token must no longer work.
    old_token_response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": original_token},
    )

    assert old_token_response.status_code == 400

    # The new token must work.
    new_token_response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": new_token},
    )

    assert new_token_response.status_code == 200

def test_resend_verification_handles_email_delivery_failure(
    client,
    db,
    sent_emails,
    monkeypatch,
):
    register_test_user(client)

    email_token = db.scalar(
        select(EmailVerificationToken)
        .where(EmailVerificationToken.token_hash.is_not(None))
        .order_by(EmailVerificationToken.created_at.desc())
    )

    assert email_token is not None

    email_token.created_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )

    db.commit()

    def mock_email_failure(**kwargs):
        raise EmailDeliveryError(
            "Unable to send verification email."
        )

    monkeypatch.setattr(
        auth_routes,
        "_send_verification_email",
        mock_email_failure,
    )

    response = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "ali@example.com"},
    )

    assert response.status_code == 502

    assert response.json()["detail"] == (
        "Unable to send the verification email. "
        "Please try again later."
    )

def test_resend_verification_observes_cooldown(
    client,
    sent_emails,
):
    register_test_user(client)

    response = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "ali@example.com"},
    )

    assert response.status_code == 200

    # Initial registration sent one email.
    # The immediate resend is suppressed by the cooldown.
    assert len(sent_emails) == 1


def test_resend_verification_does_not_reveal_unknown_email(
    client,
    sent_emails,
):
    response = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "unknown@example.com"},
    )

    assert response.status_code == 200
    assert len(sent_emails) == 0


def test_resend_verification_does_not_send_for_verified_user(
    client,
    sent_emails,
):
    register_test_user(client)

    token = extract_token(sent_emails[0])

    verification_response = client.post(
        "/api/v1/auth/verify-email",
        json={"token": token},
    )

    assert verification_response.status_code == 200

    resend_response = client.post(
        "/api/v1/auth/resend-verification",
        json={"email": "ali@example.com"},
    )

    assert resend_response.status_code == 200
    assert len(sent_emails) == 1


def test_registration_endpoint_rejects_invalid_email(
    client,
    sent_emails,
):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ali Arham",
            "email": "invalid-email",
            "password": "QueueLess@Secure123",
        },
    )

    assert response.status_code == 422
    assert len(sent_emails) == 0


def test_registration_endpoint_rejects_short_password(
    client,
    sent_emails,
):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ali Arham",
            "email": "ali@example.com",
            "password": "short",
        },
    )

    assert response.status_code == 422
    assert len(sent_emails) == 0


def test_registration_endpoint_requires_all_fields(
    client,
    sent_emails,
):
    response = client.post(
        "/api/v1/auth/register",
        json={
            "full_name": "Ali Arham",
            "email": "ali@example.com",
        },
    )

    assert response.status_code == 422
    assert len(sent_emails) == 0
