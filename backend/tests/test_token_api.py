
from datetime import date

import pytest

from fastapi.testclient import TestClient

from app.db.database import get_db
from app.db.models.business import Business
from app.db.models.user import User
from app.services.password import hash_password
from main import app
from settings import settings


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
            "start_time": "09:00:00",
            "end_time": "17:00:00",
        },
        headers=headers,
    )

    assert response.status_code == 201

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
