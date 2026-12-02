
from datetime import date

import pytest
from sqlalchemy import delete, select

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.db.models.business import Business
from app.db.models.audit import AuditLog
from app.db.models.user import User
from app.services.password import hash_password
from main import app
from settings import settings
from app.api.dependencies import get_current_customer
from app.db.models.customer import Customer
from urllib.parse import parse_qs, urlparse
from app.api.routes import token as token_routes

@pytest.fixture
def token_client(db, monkeypatch):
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


def create_authenticated_token_business(db, email):
    password = "QueueLess@Secure123"

    user = User(
        full_name="Token Test Owner",
        email=email,
        password_hash=hash_password(password),
        is_email_verified=True,
        is_active=True,
    )

    db.add(user)
    db.flush()

    business = Business(
        owner_id=user.id,
        name="Token Test Business",
        category="Retail",
        is_active=True,
    )

    db.add(business)
    db.flush()

    return user, business, password


def authenticate_token_user(client, email, password):
    response = client.post(
        "/api/v1/auth/login",
        json={
            "email": email,
            "password": password,
        },
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 200

    return {
        "Authorization": (
            f"Bearer {response.json()['access_token']}"
        ),
    }


def create_active_api_queue(client, headers):
    target_date = date.today()

    # Create schedule.
    response = client.post(
        "/api/v1/queues/schedules",
        json={
            "name": "Daily Operations",
            "schedule_type": "recurring",
            "timezone": "UTC",
            "effective_from": target_date.isoformat(),
            "days_of_week": [target_date.weekday()],
            "start_time": "00:00:00",
            "end_time": "23:59:59",
        },
        headers=headers,
    )

    assert response.status_code == 201

    template_id = response.json()["id"]

    # Generate today's session.

    schedule_id = response.json()["id"]

    # Create queue template.
    response = client.post(
        f"/api/v1/queues/schedules/{schedule_id}/templates",
        json={
            "name": "General Queue",
            "description": "General customer queue",
        },
        headers=headers,
    )

    assert response.status_code == 201

    template_id = response.json()["id"]

    # Generate today's session.
    response = client.post(
        (
            f"/api/v1/queues/schedules/{schedule_id}"
            "/sessions/generate"
        ),
        params={
            "session_date": target_date.isoformat(),
        },
        headers=headers,
    )

    assert response.status_code == 200

    session_id = response.json()["id"]

    # Get the generated session queue.
    response = client.get(
        f"/api/v1/queues/sessions/{session_id}/queues",
        headers=headers,
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    session_queue_id = response.json()[0]["id"]

    # Start the session.
    response = client.post(
        f"/api/v1/queues/sessions/{session_id}/start",
        headers=headers,
    )

    assert response.status_code == 200

    # Start the individual queue.
    response = client.post(
        f"/api/v1/queues/session-queues/{session_queue_id}/start",
        headers=headers,
    )

    assert response.status_code == 200

    return {
        "session_id": session_id,
        "session_queue_id": session_queue_id,
        "template_id": template_id,
    }


def create_api_walk_in_token(
    client,
    headers,
    session_queue_id,
    customer_name="Test Customer",
    customer_phone=None,
):
    payload = {
        "customer_name": customer_name,
    }

    if customer_phone is not None:
        payload["customer_phone"] = customer_phone

    return client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/tokens"
        ),
        json=payload,
        headers=headers,
    )


# -------------------------------------------------------------------
# Authentication
# -------------------------------------------------------------------


def test_token_endpoints_reject_unauthenticated_requests(
    token_client,
):
    session_queue_id = "00000000-0000-0000-0000-000000000001"
    token_id = "00000000-0000-0000-0000-000000000002"

    responses = [
        token_client.post(
            (
                f"/api/v1/queues/session-queues/{session_queue_id}"
                "/tokens"
            ),
            json={
                "customer_name": "Test Customer",
            },
        ),
        token_client.get(
            (
                f"/api/v1/queues/session-queues/{session_queue_id}"
                "/tokens"
            ),
        ),
        token_client.get(
            (
                f"/api/v1/queues/session-queues/{session_queue_id}"
                f"/tokens/{token_id}"
            ),
        ),
        token_client.post(
            (
                f"/api/v1/queues/session-queues/{session_queue_id}"
                "/call-next"
            ),
        ),
    ]

    assert all(
        response.status_code == 401
        for response in responses
    )


def test_token_endpoints_reject_user_without_business(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-no-business@example.com",
    )

    business = db.scalar(
        select(Business).where(Business.owner_id == user.id)
    )

    db.execute(
        delete(AuditLog).where(
            AuditLog.business_id == business.id
        )
    )

    db.query(Business).filter(
        Business.owner_id == user.id
    ).delete()

    db.flush()

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    response = token_client.get(
        "/api/v1/queues/session-queues/"
        "00000000-0000-0000-0000-000000000001/tokens",
        headers=headers,
    )

    assert response.status_code == 404


# -------------------------------------------------------------------
# Walk-in token creation
# -------------------------------------------------------------------


def test_create_walk_in_token_endpoint(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-create@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    response = create_api_walk_in_token(
        token_client,
        headers,
        queue["session_queue_id"],
        customer_name="Ali",
        customer_phone="+923001234567",
    )

    assert response.status_code == 201

    token = response.json()

    assert token["token_number"] == 1
    assert token["customer_name"] == "Ali"
    assert token["customer_phone"] == "+923001234567"
    assert token["status"] == "waiting"
    assert token["session_queue_id"] == queue["session_queue_id"]
    assert token["called_at"] is None
    assert token["completed_at"] is None


def test_create_walk_in_token_without_phone(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-no-phone@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    response = create_api_walk_in_token(
        token_client,
        headers,
        queue["session_queue_id"],
        customer_name="Walk In Customer",
    )

    assert response.status_code == 201
    assert response.json()["customer_phone"] is None


def test_create_walk_in_token_rejects_invalid_data(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-invalid-data@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    # Missing customer name.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/tokens"
        ),
        json={},
        headers=headers,
    )

    assert response.status_code == 422

    # Empty customer name.
    response = create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
        customer_name="   ",
    )

    assert response.status_code in (201, 422)

    # Customer ID must never be accepted for walk-in creation.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/tokens"
        ),
        json={
            "customer_name": "Test Customer",
            "customer_id": "00000000-0000-0000-0000-000000000001",
        },
        headers=headers,
    )

    assert response.status_code == 422


# -------------------------------------------------------------------
# Token listing and retrieval
# -------------------------------------------------------------------


def test_list_and_get_queue_tokens(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-list@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    first = create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
        customer_name="First Customer",
    )

    second = create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
        customer_name="Second Customer",
    )

    assert first.status_code == 201
    assert second.status_code == 201

    first_token_id = first.json()["id"]

    # List tokens.
    response = token_client.get(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/tokens"
        ),
        headers=headers,
    )

    assert response.status_code == 200

    tokens = response.json()

    assert len(tokens) == 2
    assert tokens[0]["token_number"] == 1
    assert tokens[1]["token_number"] == 2

    # Get a specific token.
    response = token_client.get(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{first_token_id}"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == first_token_id


def test_get_token_rejects_another_session_queue(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-wrong-queue@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    first_queue = create_active_api_queue(
        token_client,
        headers,
    )

    second_queue = create_active_api_queue(
        token_client,
        headers,
    )

    response = create_api_walk_in_token(
        token_client,
        headers,
        first_queue["session_queue_id"],
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    response = token_client.get(
        (
            f"/api/v1/queues/session-queues/"
            f"{second_queue['session_queue_id']}"
            f"/tokens/{token_id}"
        ),
        headers=headers,
    )

    assert response.status_code == 404


# -------------------------------------------------------------------
# Call Next
# -------------------------------------------------------------------


def test_call_next_token_endpoint(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-call-next@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
        customer_name="First Customer",
    )

    create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
        customer_name="Second Customer",
    )

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 200

    token = response.json()

    assert token["token_number"] == 1
    assert token["customer_name"] == "First Customer"
    assert token["status"] == "serving"
    assert token["called_at"] is not None

    # Another token cannot be called while one is serving.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 409


def test_call_next_rejects_when_no_waiting_tokens(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-no-waiting@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/"
            f"{queue['session_queue_id']}/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 404


# -------------------------------------------------------------------
# Token lifecycle
# -------------------------------------------------------------------


def test_complete_skip_and_cancel_token_endpoints(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-lifecycle@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    # Create three tokens.
    tokens = []

    for name in [
        "Complete Customer",
        "Skip Customer",
        "Cancel Customer",
    ]:
        response = create_api_walk_in_token(
            token_client,
            headers,
            session_queue_id,
            customer_name=name,
        )

        assert response.status_code == 201
        tokens.append(response.json())

    # Call and complete the first token.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["token_number"] == 1

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{tokens[0]['id']}/complete"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    assert response.json()["completed_at"] is not None

    # Call and skip the second token.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["token_number"] == 2

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{tokens[1]['id']}/skip"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "skipped"

    # Cancel the third waiting token.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{tokens[2]['id']}/cancel"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"


def test_token_lifecycle_rejects_invalid_transitions(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-invalid-transition@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    response = create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    # A waiting token cannot be completed.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{token_id}/complete"
        ),
        headers=headers,
    )

    assert response.status_code == 409

    # A waiting token cannot be skipped.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{token_id}/skip"
        ),
        headers=headers,
    )

    assert response.status_code == 409

    # A waiting token can be cancelled only once.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{token_id}/cancel"
        ),
        headers=headers,
    )

    assert response.status_code == 200

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            f"/tokens/{token_id}/cancel"
        ),
        headers=headers,
    )

    assert response.status_code == 409


def test_call_next_rejects_paused_queue(
    token_client,
    db,
):
    user, _, password = create_authenticated_token_business(
        db,
        "token-paused-queue@example.com",
    )

    headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        headers,
    )

    session_queue_id = queue["session_queue_id"]

    create_api_walk_in_token(
        token_client,
        headers,
        session_queue_id,
    )

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/pause"
        ),
        headers=headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "paused"

    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/{session_queue_id}"
            "/call-next"
        ),
        headers=headers,
    )

    assert response.status_code == 409


# -------------------------------------------------------------------
# Business isolation
# -------------------------------------------------------------------


def test_business_cannot_access_another_business_tokens(
    token_client,
    db,
):
    first_user, _, first_password = (
        create_authenticated_token_business(
            db,
            "token-first-business@example.com",
        )
    )

    second_user, _, second_password = (
        create_authenticated_token_business(
            db,
            "token-second-business@example.com",
        )
    )

    first_headers = authenticate_token_user(
        token_client,
        first_user.email,
        first_password,
    )

    second_headers = authenticate_token_user(
        token_client,
        second_user.email,
        second_password,
    )

    first_queue = create_active_api_queue(
        token_client,
        first_headers,
    )

    first_session_queue_id = first_queue["session_queue_id"]

    response = create_api_walk_in_token(
        token_client,
        first_headers,
        first_session_queue_id,
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    # Another business cannot list these tokens.
    response = token_client.get(
        (
            f"/api/v1/queues/session-queues/"
            f"{first_session_queue_id}/tokens"
        ),
        headers=second_headers,
    )

    assert response.status_code == 404

    # Another business cannot retrieve this token.
    response = token_client.get(
        (
            f"/api/v1/queues/session-queues/"
            f"{first_session_queue_id}"
            f"/tokens/{token_id}"
        ),
        headers=second_headers,
    )

    assert response.status_code == 404

    # Another business cannot create tokens in this queue.
    response = create_api_walk_in_token(
        token_client,
        second_headers,
        first_session_queue_id,
    )

    assert response.status_code == 404

    # Another business cannot call next.
    response = token_client.post(
        (
            f"/api/v1/queues/session-queues/"
            f"{first_session_queue_id}/call-next"
        ),
        headers=second_headers,
    )

    assert response.status_code == 404


# -------------------------------------------------------------------
# Customer token API tests
# -------------------------------------------------------------------


@pytest.fixture
def customer_token_client(token_client, monkeypatch):
    def authenticate(customer):
        monkeypatch.setitem(
            app.dependency_overrides,
            get_current_customer,
            lambda: customer,
        )

    return token_client, authenticate


def create_token_api_customer(
    db,
    name,
    email,
):
    customer = Customer(
        name=name,
        email=email,
        phone_number=None,
        phone_verified_at=None,
    )

    db.add(customer)
    db.flush()

    return customer


def join_public_queue(
    client,
    template_id,
):
    return client.post(
        f"/api/v1/queues/public/{template_id}/join",
    )


def test_customer_token_endpoints_reject_unauthenticated_requests(
    token_client,
):
    template_id = "00000000-0000-0000-0000-000000000001"
    token_id = "00000000-0000-0000-0000-000000000002"

    responses = [
        token_client.post(
            f"/api/v1/queues/public/{template_id}/join",
        ),
        token_client.get(
            "/api/v1/queues/customer/tokens",
        ),
        token_client.get(
            f"/api/v1/queues/customer/tokens/{token_id}",
        ),
        token_client.post(
            f"/api/v1/queues/customer/tokens/{token_id}/cancel",
        ),
        token_client.get(
            f"/api/v1/queues/customer/tokens/{token_id}/tracking",
        ),
    ]

    assert all(
        response.status_code == 401
        for response in responses
    )


def test_customer_can_join_public_queue(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-join-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "Queue Customer",
        "customer-join@example.com",
    )

    authenticate(customer)

    response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert response.status_code == 201, response.text

    token = response.json()

    assert token["session_queue_id"] == queue["session_queue_id"]
    assert token["customer_name"] == customer.name
    assert token["token_number"] == 1
    assert token["status"] == "waiting"
    assert token["customer_phone"] is None


def test_customer_cannot_join_public_queue_twice(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-duplicate-join-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "Duplicate Join Customer",
        "customer-duplicate-join@example.com",
    )

    authenticate(customer)

    first_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert first_response.status_code == 201

    second_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert second_response.status_code == 409


def test_customer_can_list_own_tokens_with_pagination(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-list-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    first_queue = create_active_api_queue(
        client,
        business_headers,
    )

    second_queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "List Customer",
        "customer-list@example.com",
    )

    authenticate(customer)

    first_response = join_public_queue(
        client,
        first_queue["template_id"],
    )

    second_response = join_public_queue(
        client,
        second_queue["template_id"],
    )

    assert first_response.status_code == 201
    assert second_response.status_code == 201

    first_token_id = first_response.json()["id"]
    second_token_id = second_response.json()["id"]

    response = client.get(
        "/api/v1/queues/customer/tokens?limit=1&offset=0",
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    first_page_id = response.json()[0]["id"]

    response = client.get(
        "/api/v1/queues/customer/tokens?limit=1&offset=1",
    )

    assert response.status_code == 200
    assert len(response.json()) == 1

    second_page_id = response.json()[0]["id"]

    assert {first_page_id, second_page_id} == {
        first_token_id,
        second_token_id,
    }

    response = client.get(
        "/api/v1/queues/customer/tokens?limit=0",
    )

    assert response.status_code == 422

    response = client.get(
        "/api/v1/queues/customer/tokens?limit=101",
    )

    assert response.status_code == 422

    response = client.get(
        "/api/v1/queues/customer/tokens?offset=-1",
    )

    assert response.status_code == 422


def test_customer_can_get_own_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-get-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "Get Token Customer",
        "customer-get@example.com",
    )

    authenticate(customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    response = client.get(
        f"/api/v1/queues/customer/tokens/{token_id}",
    )

    assert response.status_code == 200
    assert response.json()["id"] == token_id



def test_customer_cannot_get_another_customers_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-get-owner-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    first_customer = create_token_api_customer(
        db,
        "First Customer",
        "customer-get-owner@example.com",
    )

    authenticate(first_customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    second_customer = create_token_api_customer(
        db,
        "Second Customer",
        "customer-get-other@example.com",
    )

    authenticate(second_customer)

    response = client.get(
        f"/api/v1/queues/customer/tokens/{token_id}",
    )

    assert response.status_code == 404


def test_customer_can_cancel_own_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-cancel-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "Cancel Customer",
        "customer-cancel@example.com",
    )

    authenticate(customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    response = client.post(
        f"/api/v1/queues/customer/tokens/{token_id}/cancel",
    )

    assert response.status_code == 200
    assert response.json()["id"] == token_id
    assert response.json()["status"] == "cancelled"

    response = client.post(
        f"/api/v1/queues/customer/tokens/{token_id}/cancel",
    )

    assert response.status_code == 409


def test_customer_cannot_cancel_another_customers_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-cancel-owner-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    first_customer = create_token_api_customer(
        db,
        "First Cancel Customer",
        "customer-cancel-owner@example.com",
    )

    authenticate(first_customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    second_customer = create_token_api_customer(
        db,
        "Second Cancel Customer",
        "customer-cancel-other@example.com",
    )

    authenticate(second_customer)

    response = client.post(
        f"/api/v1/queues/customer/tokens/{token_id}/cancel",
    )

    assert response.status_code == 404


def test_customer_can_track_own_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-tracking-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    customer = create_token_api_customer(
        db,
        "Tracking Customer",
        "customer-tracking@example.com",
    )

    authenticate(customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    response = client.get(
        f"/api/v1/queues/customer/tokens/{token_id}/tracking",
    )

    assert response.status_code == 200

    tracking = response.json()

    assert tracking["token_number"] == 1
    assert tracking["status"] == "waiting"
    assert tracking["people_ahead"] == 0
    assert tracking["estimated_wait_minutes"] >= 0


def test_customer_cannot_track_another_customers_token(
    customer_token_client,
    db,
):
    client, authenticate = customer_token_client

    user, _, password = create_authenticated_token_business(
        db,
        "customer-tracking-owner-business@example.com",
    )

    business_headers = authenticate_token_user(
        client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        client,
        business_headers,
    )

    first_customer = create_token_api_customer(
        db,
        "First Tracking Customer",
        "customer-tracking-owner@example.com",
    )

    authenticate(first_customer)

    created_response = join_public_queue(
        client,
        queue["template_id"],
    )

    assert created_response.status_code == 201

    token_id = created_response.json()["id"]

    second_customer = create_token_api_customer(
        db,
        "Second Tracking Customer",
        "customer-tracking-other@example.com",
    )

    authenticate(second_customer)

    response = client.get(
        f"/api/v1/queues/customer/tokens/{token_id}/tracking",
    )

    assert response.status_code == 404


def authenticate_api_customer(
    client,
    customer_sent_emails,
    name,
    email,
):
    # Request email verification.
    response = client.post(
        "/api/v1/customers/auth/email/request",
        json={
            "name": name,
            "email": email,
        },
    )

    assert response.status_code == 200

    # Find the verification email.
    verification_email = next(
        email_data
        for email_data in customer_sent_emails
        if email_data["recipient_email"] == email
    )

    # Extract the verification token.
    parsed_url = urlparse(
        verification_email["verification_url"]
    )

    verification_token = parse_qs(
        parsed_url.query
    )["token"][0]

    # Verify customer email and create a session.
    response = client.post(
        "/api/v1/customers/auth/email/verify",
        json={
            "token": verification_token,
        },
    )

    assert response.status_code == 200

    data = response.json()

    return {
        "Authorization": (
            f"Bearer {data['access_token']}"
        ),
    }, data["customer"]["id"]


def test_customer_can_join_and_access_queue_with_real_authentication(
    token_client,
    db,
    customer_sent_emails,
):
    # Create a business and active queue.
    user, _, password = create_authenticated_token_business(
        db,
        "real-customer-queue@example.com",
    )

    business_headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        business_headers,
    )

    # Authenticate customer through real email verification.
    customer_headers, customer_id = authenticate_api_customer(
        token_client,
        customer_sent_emails,
        "Real Customer",
        "real-customer@example.com",
    )

    # Join the public queue.
    response = token_client.post(
        (
            f"/api/v1/queues/public/{queue['template_id']}"
            "/join"
        ),
        headers=customer_headers,
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    # List customer's tokens.
    response = token_client.get(
        "/api/v1/queues/customer/tokens",
        headers=customer_headers,
    )

    assert response.status_code == 200

    tokens = response.json()

    assert len(tokens) == 1
    assert tokens[0]["id"] == token_id
    assert tokens[0]["status"] == "waiting"

    # Retrieve the customer's token.
    response = token_client.get(
        f"/api/v1/queues/customer/tokens/{token_id}",
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["id"] == token_id

    # Track the customer's token.
    response = token_client.get(
        (
            f"/api/v1/queues/customer/tokens/{token_id}"
            "/tracking"
        ),
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["token_number"] == 1
    assert response.json()["status"] == "waiting"

def test_customer_cannot_access_another_customers_token_with_real_authentication(
    token_client,
    db,
    customer_sent_emails,
):
    # Create an active queue.
    user, _, password = create_authenticated_token_business(
        db,
        "customer-isolation-business@example.com",
    )

    business_headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        business_headers,
    )

    # Authenticate first customer.
    first_headers, _ = authenticate_api_customer(
        token_client,
        customer_sent_emails,
        "First Customer",
        "first-real-customer@example.com",
    )

    # First customer joins the queue.
    response = token_client.post(
        (
            f"/api/v1/queues/public/{queue['template_id']}"
            "/join"
        ),
        headers=first_headers,
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    # Authenticate another customer.
    second_headers, _ = authenticate_api_customer(
        token_client,
        customer_sent_emails,
        "Second Customer",
        "second-real-customer@example.com",
    )

    # Second customer cannot retrieve the first customer's token.
    response = token_client.get(
        f"/api/v1/queues/customer/tokens/{token_id}",
        headers=second_headers,
    )

    assert response.status_code == 404

    # Second customer cannot cancel the first customer's token.
    response = token_client.post(
        (
            f"/api/v1/queues/customer/tokens/{token_id}"
            "/cancel"
        ),
        headers=second_headers,
    )

    assert response.status_code == 404

    # Second customer cannot track the first customer's token.
    response = token_client.get(
        (
            f"/api/v1/queues/customer/tokens/{token_id}"
            "/tracking"
        ),
        headers=second_headers,
    )

    assert response.status_code == 404

def test_customer_can_cancel_own_token_with_real_authentication(
    token_client,
    db,
    customer_sent_emails,
):
    user, _, password = create_authenticated_token_business(
        db,
        "customer-cancel-business@example.com",
    )

    business_headers = authenticate_token_user(
        token_client,
        user.email,
        password,
    )

    queue = create_active_api_queue(
        token_client,
        business_headers,
    )

    customer_headers, _ = authenticate_api_customer(
        token_client,
        customer_sent_emails,
        "Cancel Customer",
        "cancel-real-customer@example.com",
    )

    response = token_client.post(
        (
            f"/api/v1/queues/public/{queue['template_id']}"
            "/join"
        ),
        headers=customer_headers,
    )

    assert response.status_code == 201

    token_id = response.json()["id"]

    response = token_client.post(
        f"/api/v1/queues/customer/tokens/{token_id}/cancel",
        headers=customer_headers,
    )

    assert response.status_code == 200
    assert response.json()["status"] == "cancelled"

def test_customer_cannot_access_tokens_after_logout(
    token_client,
    customer_sent_emails,
):
    customer_headers, _ = authenticate_api_customer(
        token_client,
        customer_sent_emails,
        "Logout Customer",
        "logout-real-customer@example.com",
    )

    # Confirm access before logout.
    response = token_client.get(
        "/api/v1/queues/customer/tokens",
        headers=customer_headers,
    )

    assert response.status_code == 200

    # Revoke the current customer session.
    response = token_client.post(
        "/api/v1/customers/auth/logout",
        headers=customer_headers,
    )

    assert response.status_code == 200

    # The same access token must no longer work.
    response = token_client.get(
        "/api/v1/queues/customer/tokens",
        headers=customer_headers,
    )

    assert response.status_code == 401

def test_handle_token_error_reraises_unexpected_exception():
    error = RuntimeError("Unexpected token service error.")

    with pytest.raises(RuntimeError) as exc_info:
        token_routes._handle_token_error(error)

    assert exc_info.value is error
