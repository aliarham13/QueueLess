from datetime import datetime, timedelta, timezone
from urllib.parse import parse_qs, urlparse

from sqlalchemy import select

from app.db.models.customer import (
    Customer,
    CustomerEmailVerification,
    CustomerSession,
)
from app.services.email import EmailDeliveryError
from app.api.routes import customer_auth as customer_auth_routes


def request_customer_verification(
    client,
    name="Ali Customer",
    email="customer@example.com",
):
    return client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "name": name,
            "email": email,
        },
    )


def extract_customer_token(email):
    parsed_url = urlparse(email["verification_url"])
    query_params = parse_qs(parsed_url.query)

    return query_params["token"][0]


def verify_customer_email(client, token):
    return client.post(
        "/api/v1/customers/auth/email/verify",
        json={"token": token},
    )


def test_customer_email_request_success(
    customer_client,
    customer_sent_emails,
):
    response = request_customer_verification(customer_client)

    assert response.status_code == 200

    assert response.json()["message"] == (
        "If this email address is eligible, "
        "a verification link will be sent shortly."
    )

    assert len(customer_sent_emails) == 1

    email = customer_sent_emails[0]

    assert email["recipient_email"] == "customer@example.com"

    parsed_url = urlparse(email["verification_url"])

    assert parsed_url.path == "/customer/verify"
    assert extract_customer_token(email)


def test_customer_email_request_does_not_create_customer_before_verification(
    customer_client,
    db,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    customer = db.scalar(
        select(Customer).where(
            Customer.email == "customer@example.com"
        )
    )

    assert customer is None

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "customer@example.com"
        )
    )

    assert verification is not None


def test_customer_email_verification_success(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    response = verify_customer_email(customer_client, token)

    assert response.status_code == 200

    data = response.json()

    assert data["customer"]["name"] == "Ali Customer"
    assert data["customer"]["email"] == "customer@example.com"
    assert data["access_token"]
    assert data["expires_in"] > 0

    assert "password" not in data
    assert "refresh_token" not in data

    assert "queueless_customer_refresh_token" in response.cookies


def test_customer_verification_creates_customer_and_session(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    response = verify_customer_email(customer_client, token)

    assert response.status_code == 200

    customer = db.scalar(
        select(Customer).where(
            Customer.email == "customer@example.com"
        )
    )

    assert customer is not None
    assert customer.phone_number is None
    assert customer.phone_verified_at is None

    sessions = db.scalars(
        select(CustomerSession).where(
            CustomerSession.customer_id == customer.id
        )
    ).all()

    assert len(sessions) == 1
    assert sessions[0].revoked_at is None


def test_customer_verification_token_can_only_be_used_once(
    customer_client,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    first_response = verify_customer_email(
        customer_client,
        token,
    )

    second_response = verify_customer_email(
        customer_client,
        token,
    )

    assert first_response.status_code == 200
    assert second_response.status_code == 400


def test_customer_verification_rejects_invalid_token(
    customer_client,
):
    response = verify_customer_email(
        customer_client,
        "x" * 32,
    )

    assert response.status_code == 400


def test_customer_verification_rejects_expired_token(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "customer@example.com"
        )
    )

    assert verification is not None

    verification.expires_at = (
        datetime.now(timezone.utc) - timedelta(minutes=1)
    )

    db.commit()

    response = verify_customer_email(customer_client, token)

    assert response.status_code == 400

    customer = db.scalar(
        select(Customer).where(
            Customer.email == "customer@example.com"
        )
    )

    assert customer is None


def test_customer_email_request_does_not_reveal_unknown_email(
    customer_client,
    customer_sent_emails,
):
    response = customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "email": "unknown@example.com",
        },
    )

    assert response.status_code == 200
    assert len(customer_sent_emails) == 0

    assert response.json()["message"] == (
        "If this email address is eligible, "
        "a verification link will be sent shortly."
    )


def test_customer_email_request_observes_resend_cooldown(
    customer_client,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    response = customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "email": "customer@example.com",
        },
    )

    assert response.status_code == 200
    assert len(customer_sent_emails) == 1


def test_customer_email_request_observes_daily_rate_limit(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "customer@example.com"
        )
    )

    assert verification is not None

    # Simulate enough time passing between requests.
    verification.last_sent_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )

    db.commit()

    for _ in range(4):
        response = customer_client.post(
            "/api/v1/customers/auth/email/request",
            json={"email": "customer@example.com"},
        )

        assert response.status_code == 200

        verification.last_sent_at = (
            datetime.now(timezone.utc) - timedelta(minutes=2)
        )
        db.commit()

    # Five emails have now been sent for this email address.
    assert len(customer_sent_emails) == 5

    verification.last_sent_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )
    db.commit()

    response = customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={"email": "customer@example.com"},
    )

    assert response.status_code == 200
    assert len(customer_sent_emails) == 5


def test_existing_customer_name_is_not_overwritten(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    first_response = verify_customer_email(
        customer_client,
        token,
    )

    assert first_response.status_code == 200

    # A subsequent request must not change the registered name.
    response = customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "name": "Different Name",
            "email": "customer@example.com",
        },
    )

    assert response.status_code == 200

    customer = db.scalar(
        select(Customer).where(
            Customer.email == "customer@example.com"
        )
    )

    assert customer.name == "Ali Customer"


def test_customer_refresh_returns_new_access_token(
    customer_client,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    verification_response = verify_customer_email(
        customer_client,
        token,
    )

    assert verification_response.status_code == 200

    old_access_token = verification_response.json()["access_token"]

    refresh_response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "http://localhost:3000",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert refresh_response.status_code == 200

    new_access_token = refresh_response.json()["access_token"]

    assert new_access_token
    assert new_access_token != old_access_token


def test_customer_refresh_rejects_missing_cookie(
    customer_client,
):
    response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "http://localhost:3000",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 401

def test_customer_refresh_rejects_invalid_cookie_and_deletes_it(
    customer_client,
):
    customer_client.cookies.set(
        "queueless_customer_refresh_token",
        "invalid-customer-refresh-token",
        path="/api/v1/customers/auth",
    )

    response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "http://localhost:3000",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 401
    assert response.json()["detail"] == (
        "Refresh token is invalid or expired. "
        "Please verify your email again."
    )

    set_cookie = response.headers.get("set-cookie", "")

    assert "queueless_customer_refresh_token=" in set_cookie
    assert "max-age=0" in set_cookie.lower()

def test_customer_me_returns_authenticated_customer(
    customer_client,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    verification_response = verify_customer_email(
        customer_client,
        token,
    )

    access_token = verification_response.json()["access_token"]

    response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200
    assert response.json()["email"] == "customer@example.com"


def test_customer_me_rejects_missing_access_token(
    customer_client,
):
    response = customer_client.get(
        "/api/v1/customers/auth/me",
    )

    assert response.status_code == 401


def test_customer_logout_revokes_current_session(
    customer_client,
    customer_sent_emails,
):
    request_customer_verification(customer_client)

    token = extract_customer_token(customer_sent_emails[0])

    verification_response = verify_customer_email(
        customer_client,
        token,
    )

    access_token = verification_response.json()["access_token"]

    response = customer_client.post(
        "/api/v1/customers/auth/logout",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200

    me_response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert me_response.status_code == 401


def test_customer_logout_all_revokes_all_sessions(
    customer_client,
    customer_sent_emails,
    db,
):
    request_customer_verification(customer_client)

    first_token = extract_customer_token(customer_sent_emails[0])

    first_response = verify_customer_email(
        customer_client,
        first_token,
    )

    assert first_response.status_code == 200

    first_access_token = first_response.json()["access_token"]

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "customer@example.com"
        )
    )

    assert verification is not None

    # Allow another verification request.
    verification.last_sent_at = (
        datetime.now(timezone.utc) - timedelta(minutes=2)
    )
    db.commit()

    second_request = customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "email": "customer@example.com",
        },
    )

    assert second_request.status_code == 200
    assert len(customer_sent_emails) == 2

    second_token = extract_customer_token(customer_sent_emails[1])

    second_response = verify_customer_email(
        customer_client,
        second_token,
    )

    assert second_response.status_code == 200

    second_access_token = second_response.json()["access_token"]

    # Both tokens belong to the same customer but different families.
    response = customer_client.post(
        "/api/v1/customers/auth/logout-all",
        headers={
            "Authorization": f"Bearer {first_access_token}",
        },
    )

    assert response.status_code == 200

    for access_token in (
        first_access_token,
        second_access_token,
    ):
        me_response = customer_client.get(
            "/api/v1/customers/auth/me",
            headers={
                "Authorization": f"Bearer {access_token}",
            },
        )

        assert me_response.status_code == 401


def test_customer_email_delivery_failure_invalidates_token(
    customer_client,
    monkeypatch,
    db,
):
    def mock_email_failure(
        recipient_email: str,
        verification_url: str,
    ):
        raise EmailDeliveryError(
            "Unable to send customer verification email."
        )

    monkeypatch.setattr(
        customer_auth_routes,
        "send_verification_email",
        mock_email_failure,
    )

    response = request_customer_verification(customer_client)

    assert response.status_code == 200

    verification = db.scalar(
        select(CustomerEmailVerification).where(
            CustomerEmailVerification.email == "customer@example.com"
        )
    )

    assert verification is not None
    assert verification.consumed_at is not None

    # The token was never delivered and must not be usable.
    assert db.scalar(
        select(Customer).where(
            Customer.email == "customer@example.com"
        )
    ) is None

def test_customer_email_delivery_failure_handles_invalidation_failure(
    customer_client,
    monkeypatch,
    caplog,
):
    def mock_email_failure(recipient_email: str, verification_url: str):
        raise EmailDeliveryError("Unable to send customer verification email.")

    def mock_invalidation_failure(
        db,
        email: str,
        token: str,
    ):
        raise RuntimeError("Unable to invalidate verification token.")

    monkeypatch.setattr(
        customer_auth_routes,
        "send_verification_email",
        mock_email_failure,
    )
    monkeypatch.setattr(
        customer_auth_routes,
        "invalidate_customer_email_verification",
        mock_invalidation_failure,
    )

    response = request_customer_verification(customer_client)

    assert response.status_code == 200
    assert response.json()["message"] == (
        "If this email address is eligible, "
        "a verification link will be sent shortly."
    )
    assert (
        "Failed to invalidate an undelivered customer "
        "verification token."
    ) in caplog.text
    assert "Customer verification email delivery failed." in caplog.text