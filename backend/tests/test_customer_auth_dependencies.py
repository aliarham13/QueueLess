from datetime import datetime, timedelta, timezone
from uuid import uuid4

import jwt

from app.db.models.customer import Customer, CustomerSession
from settings import settings


def create_test_token(token_type):
    now = datetime.now(timezone.utc)

    return jwt.encode(
        {
            "sub": str(uuid4()),
            "jti": str(uuid4()),
            "family_id": str(uuid4()),
            "type": token_type,
            "ver": 1,
            "iat": now,
            "exp": now + timedelta(minutes=15),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


def test_customer_endpoint_rejects_business_access_token(
    customer_client,
):
    business_token = create_test_token("access")

    response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {business_token}",
        },
    )

    assert response.status_code == 401


def test_business_endpoint_rejects_customer_access_token(
    customer_client,
    customer_sent_emails,
):
    from urllib.parse import parse_qs, urlparse

    customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "name": "Customer",
            "email": "dependency@example.com",
        },
    )

    parsed_url = urlparse(
        customer_sent_emails[0]["verification_url"]
    )
    token = parse_qs(parsed_url.query)["token"][0]

    verification_response = customer_client.post(
        "/api/v1/customers/auth/email/verify",
        json={"token": token},
    )

    customer_access_token = verification_response.json()["access_token"]

    response = customer_client.get(
        "/api/v1/auth/me",
        headers={
            "Authorization": f"Bearer {customer_access_token}",
        },
    )

    assert response.status_code == 401


def test_customer_dependency_rejects_nonexistent_customer(
    customer_client,
):
    token = create_test_token("customer_access")

    response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401


def test_customer_dependency_rejects_customer_without_active_session(
    customer_client,
    db,
):
    customer = Customer(
        name="Inactive Session Customer",
        email="inactive-session@example.com",
        phone_number=None,
        phone_verified_at=None,
    )

    db.add(customer)
    db.flush()

    token = jwt.encode(
        {
            "sub": str(customer.id),
            "jti": str(uuid4()),
            "family_id": str(uuid4()),
            "type": "customer_access",
            "iat": datetime.now(timezone.utc),
            "exp": datetime.now(timezone.utc) + timedelta(minutes=15),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )

    response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {token}",
        },
    )

    assert response.status_code == 401


def test_customer_dependency_accepts_active_session(
    customer_client,
    customer_sent_emails,
):
    from urllib.parse import parse_qs, urlparse

    customer_client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "name": "Active Customer",
            "email": "active-session@example.com",
        },
    )

    parsed_url = urlparse(
        customer_sent_emails[0]["verification_url"]
    )
    token = parse_qs(parsed_url.query)["token"][0]

    verification_response = customer_client.post(
        "/api/v1/customers/auth/email/verify",
        json={"token": token},
    )

    access_token = verification_response.json()["access_token"]

    response = customer_client.get(
        "/api/v1/customers/auth/me",
        headers={
            "Authorization": f"Bearer {access_token}",
        },
    )

    assert response.status_code == 200
    assert response.json()["email"] == "active-session@example.com"