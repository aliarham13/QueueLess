
import asyncio
import json
from contextlib import contextmanager
from types import SimpleNamespace
from uuid import uuid4

import jwt
import pytest

from fastapi import HTTPException
from fastapi.testclient import TestClient
from fastapi.websockets import WebSocketDisconnect

from app.api import dependencies
from app.api.routes import websocket as websocket_routes
from app.db.database import SessionLocal
from app.services.realtime import (
    NOTIFICATION_CHANNEL,
    QueueConnectionManager,
    publish_queue_event,
)
from main import app
from settings import settings


def _mock_session_local(
    monkeypatch,
    db,
):
    @contextmanager
    def session_local():
        yield db

    monkeypatch.setattr(
        websocket_routes,
        "SessionLocal",
        session_local,
    )


def _websocket_headers():
    return {
        "origin": settings.frontend_url.rstrip("/"),
    }


def _create_access_token(
    token_type="access",
):
    now = int(
        __import__("time").time()
    )

    payload = {
        "sub": str(uuid4()),
        "jti": str(uuid4()),
        "family_id": str(uuid4()),
        "type": token_type,
        "iat": now,
        "exp": now + 300,
    }

    if token_type == "access":
        payload["ver"] = 0

    return jwt.encode(
        payload,
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )


class FakeWebSocket:
    def __init__(self):
        self.messages = []

    async def send_json(self, message):
        self.messages.append(message)


class BrokenWebSocket:
    async def send_json(self, message):
        raise RuntimeError("WebSocket connection failed.")


# ------------------------------------------------------------------
# Authentication helper tests
# ------------------------------------------------------------------


def test_decode_access_token_accepts_valid_token():
    token = _create_access_token()

    payload = dependencies.decode_access_token(token)

    assert payload["type"] == "access"
    assert payload["ver"] == 0


def test_decode_access_token_rejects_customer_token():
    token = _create_access_token(
        token_type="customer_access",
    )

    with pytest.raises(HTTPException) as error:
        dependencies.decode_access_token(token)

    assert error.value.status_code == 401


def test_decode_access_token_rejects_invalid_token():
    with pytest.raises(HTTPException) as error:
        dependencies.decode_access_token(
            "invalid-token"
        )

    assert error.value.status_code == 401


def test_decode_customer_access_token_accepts_valid_token():
    token = _create_access_token(
        token_type="customer_access",
    )

    payload = dependencies.get_customer_access_token_payload(
        token
    )

    assert payload["type"] == "customer_access"


def test_decode_customer_access_token_rejects_business_token():
    token = _create_access_token()

    with pytest.raises(HTTPException) as error:
        dependencies.get_customer_access_token_payload(
            token
        )

    assert error.value.status_code == 401


# ------------------------------------------------------------------
# Business WebSocket tests
# ------------------------------------------------------------------


def test_business_websocket_accepts_owned_session_queue(
    monkeypatch,
):
    session_queue_id = uuid4()
    business_id = uuid4()

    db = SimpleNamespace(
        scalar=lambda query: SimpleNamespace(
            id=session_queue_id,
            business_id=business_id,
        )
    )

    user = SimpleNamespace(
        id=uuid4(),
    )

    business = SimpleNamespace(
        id=business_id,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    monkeypatch.setattr(
        websocket_routes,
        "decode_access_token",
        lambda token: {"sub": str(user.id)},
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_user_from_payload",
        lambda payload, db: user,
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_business_from_user",
        lambda current_user, db: business,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            (
                "/api/v1/ws/business/"
                f"session-queues/{session_queue_id}"
            ),
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-business-token",
                }
            )

            response = websocket.receive_json()

            assert response == {
                "type": "connected",
                "channel": "business",
                "session_queue_id": str(session_queue_id),
            }

    assert (
        str(session_queue_id)
        not in websocket_routes.queue_connection_manager.business_connections
    )


def test_business_websocket_rejects_queue_owned_by_another_business(
    monkeypatch,
):
    session_queue_id = uuid4()
    business_id = uuid4()

    db = SimpleNamespace(
        scalar=lambda query: None,
    )

    user = SimpleNamespace(
        id=uuid4(),
    )

    business = SimpleNamespace(
        id=business_id,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    monkeypatch.setattr(
        websocket_routes,
        "decode_access_token",
        lambda token: {"sub": str(user.id)},
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_user_from_payload",
        lambda payload, db: user,
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_business_from_user",
        lambda current_user, db: business,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            (
                "/api/v1/ws/business/"
                f"session-queues/{session_queue_id}"
            ),
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-business-token",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4403


def test_business_websocket_rejects_invalid_access_token(
    monkeypatch,
):
    session_queue_id = uuid4()

    def reject_token(token):
        raise HTTPException(
            status_code=401,
            detail="Invalid token.",
        )

    monkeypatch.setattr(
        websocket_routes,
        "decode_access_token",
        reject_token,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            (
                "/api/v1/ws/business/"
                f"session-queues/{session_queue_id}"
            ),
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "invalid-token",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4401


# ------------------------------------------------------------------
# Public WebSocket tests
# ------------------------------------------------------------------


def test_public_websocket_accepts_active_queue_template(
    monkeypatch,
):
    template_id = uuid4()
    business_id = uuid4()

    template = SimpleNamespace(
        id=template_id,
        business_id=business_id,
    )

    business = SimpleNamespace(
        id=business_id,
        is_active=True,
    )

    db = SimpleNamespace(
        scalar=lambda query: template,
        get=lambda model, identity: business,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/public/queues/{template_id}",
            headers=_websocket_headers(),
        ) as websocket:
            response = websocket.receive_json()

            assert response == {
                "type": "connected",
                "channel": "public",
                "template_id": str(template_id),
            }


def test_public_websocket_rejects_inactive_queue_template(
    monkeypatch,
):
    template_id = uuid4()

    db = SimpleNamespace(
        scalar=lambda query: None,
        get=lambda model, identity: None,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/public/queues/{template_id}",
            headers=_websocket_headers(),
        ) as websocket:
            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4404


def test_public_websocket_rejects_inactive_business(
    monkeypatch,
):
    template_id = uuid4()
    business_id = uuid4()

    template = SimpleNamespace(
        id=template_id,
        business_id=business_id,
    )

    business = SimpleNamespace(
        id=business_id,
        is_active=False,
    )

    db = SimpleNamespace(
        scalar=lambda query: template,
        get=lambda model, identity: business,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/public/queues/{template_id}",
            headers=_websocket_headers(),
        ) as websocket:
            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4404


# ------------------------------------------------------------------
# Customer WebSocket tests
# ------------------------------------------------------------------


def test_customer_websocket_accepts_own_token(
    monkeypatch,
):
    token_id = uuid4()
    customer_id = uuid4()
    session_queue_id = uuid4()

    customer = SimpleNamespace(
        id=customer_id,
    )

    queue_token = SimpleNamespace(
        id=token_id,
        customer_id=customer_id,
        session_queue_id=session_queue_id,
    )

    db = SimpleNamespace(
        scalar=lambda query: queue_token,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_access_token_payload",
        lambda token: {
            "sub": str(customer_id),
        },
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_from_payload",
        lambda payload, db: customer,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/customer/tokens/{token_id}",
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-customer-token",
                }
            )

            response = websocket.receive_json()

            assert response == {
                "type": "connected",
                "channel": "customer",
                "token_id": str(token_id),
            }

    assert str(token_id) not in (
        websocket_routes.queue_connection_manager.customer_connections
    )


def test_customer_websocket_rejects_another_customers_token(
    monkeypatch,
):
    token_id = uuid4()
    customer_id = uuid4()

    customer = SimpleNamespace(
        id=customer_id,
    )

    db = SimpleNamespace(
        scalar=lambda query: None,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_access_token_payload",
        lambda token: {
            "sub": str(customer_id),
        },
    )

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_from_payload",
        lambda payload, db: customer,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/customer/tokens/{token_id}",
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-customer-token",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4403


def test_customer_websocket_rejects_invalid_customer_token(
    monkeypatch,
):
    token_id = uuid4()

    def reject_token(token):
        raise HTTPException(
            status_code=401,
            detail="Invalid customer token.",
        )

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_access_token_payload",
        reject_token,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/customer/tokens/{token_id}",
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "invalid-customer-token",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4401


# ------------------------------------------------------------------
# WebSocket origin and authentication protocol tests
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "channel",
    [
        "business",
        "public",
        "customer",
    ],
)
def test_websocket_rejects_invalid_origin(channel):
    resource_id = uuid4()

    paths = {
        "business": (
            "/api/v1/ws/business/"
            f"session-queues/{resource_id}"
        ),
        "public": (
            f"/api/v1/ws/public/queues/{resource_id}"
        ),
        "customer": (
            f"/api/v1/ws/customer/tokens/{resource_id}"
        ),
    }

    with TestClient(app) as client:
        with pytest.raises(
            WebSocketDisconnect
        ) as error:
            with client.websocket_connect(
                paths[channel],
                headers={
                    "origin": "https://untrusted.example",
                },
            ):
                pass

        assert error.value.code == 1008


def test_business_websocket_rejects_missing_authentication_message():
    session_queue_id = uuid4()

    with TestClient(app) as client:
        with client.websocket_connect(
            (
                "/api/v1/ws/business/"
                f"session-queues/{session_queue_id}"
            ),
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "invalid",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4401

def test_customer_websocket_rejects_missing_authentication_message():
    token_id = uuid4()

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/customer/tokens/{token_id}",
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "invalid",
                }
            )

            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4401

@pytest.mark.parametrize(
    "channel",
    [
        "business",
        "customer",
    ],
)
def test_authenticated_websocket_closes_when_authentication_times_out(
    channel,
    monkeypatch,
):
    monkeypatch.setattr(
        websocket_routes,
        "AUTH_TIMEOUT_SECONDS",
        0.01,
    )

    resource_id = uuid4()

    paths = {
        "business": (
            "/api/v1/ws/business/"
            f"session-queues/{resource_id}"
        ),
        "customer": (
            f"/api/v1/ws/customer/tokens/{resource_id}"
        ),
    }

    with TestClient(app) as client:
        with client.websocket_connect(
            paths[channel],
            headers=_websocket_headers(),
        ) as websocket:
            with pytest.raises(
                WebSocketDisconnect
            ) as error:
                websocket.receive_json()

            assert error.value.code == 4408
# ------------------------------------------------------------------
# Connection manager tests
# ------------------------------------------------------------------


def test_queue_notification_reaches_business_public_and_customers():
    manager = QueueConnectionManager()

    session_queue_id = uuid4()
    template_id = uuid4()

    business_socket = FakeWebSocket()
    public_socket = FakeWebSocket()
    customer_socket = FakeWebSocket()

    manager.connect_business(
        session_queue_id,
        business_socket,
    )

    manager.connect_public(
        template_id,
        public_socket,
    )

    manager.connect_customer(
        uuid4(),
        session_queue_id,
        customer_socket,
    )

    asyncio.run(
        manager.broadcast_notification(
            {
                "event": "queue.paused",
                "session_queue_id": str(session_queue_id),
                "template_id": str(template_id),
                "token_id": None,
                "customer_id": None,
            }
        )
    )

    assert business_socket.messages == [
        {
            "type": "queue.updated",
            "session_queue_id": str(session_queue_id),
            "event": "queue.paused",
        }
    ]

    assert public_socket.messages == [
        {
            "type": "queue.updated",
            "template_id": str(template_id),
            "event": "queue.paused",
        }
    ]

    assert customer_socket.messages == [
        {
            "type": "queue.updated",
            "session_queue_id": str(session_queue_id),
            "event": "queue.paused",
        }
    ]


def test_token_notification_only_reaches_owning_customer():
    manager = QueueConnectionManager()

    token_id = uuid4()
    customer_id = uuid4()
    session_queue_id = uuid4()

    customer_socket = FakeWebSocket()
    another_customer_socket = FakeWebSocket()

    manager.connect_customer(
        token_id,
        session_queue_id,
        customer_socket,
    )

    manager.connect_customer(
        uuid4(),
        session_queue_id,
        another_customer_socket,
    )

    asyncio.run(
        manager.broadcast_notification(
            {
                "event": "token.called",
                "session_queue_id": str(session_queue_id),
                "template_id": None,
                "token_id": str(token_id),
                "customer_id": str(customer_id),
            }
        )
    )

    # Both customers receive the queue-level update.
    assert customer_socket.messages == [
        {
            "type": "queue.updated",
            "session_queue_id": str(session_queue_id),
            "event": "token.called",
        },
        {
            "type": "token.updated",
            "token_id": str(token_id),
            "event": "token.called",
        },
    ]

    # Only the owner receives the private token update.
    assert another_customer_socket.messages == [
        {
            "type": "queue.updated",
            "session_queue_id": str(session_queue_id),
            "event": "token.called",
        }
    ]


def test_customer_receives_no_private_customer_information():
    manager = QueueConnectionManager()

    token_id = uuid4()
    customer_id = uuid4()
    session_queue_id = uuid4()

    customer_socket = FakeWebSocket()

    manager.connect_customer(
        token_id,
        session_queue_id,
        customer_socket,
    )

    asyncio.run(
        manager.broadcast_notification(
            {
                "event": "token.completed",
                "session_queue_id": str(session_queue_id),
                "template_id": None,
                "token_id": str(token_id),
                "customer_id": str(customer_id),
                "customer_name": "Private Name",
                "customer_phone": "03000000000",
            }
        )
    )

    assert customer_socket.messages == [
        {
            "type": "queue.updated",
            "session_queue_id": str(session_queue_id),
            "event": "token.completed",
        },
        {
            "type": "token.updated",
            "token_id": str(token_id),
            "event": "token.completed",
        },
    ]

    for message in customer_socket.messages:
        assert "customer_name" not in message
        assert "customer_phone" not in message
        assert "customer_id" not in message


def test_connection_manager_disconnects_all_customer_groups():
    manager = QueueConnectionManager()

    token_id = uuid4()
    session_queue_id = uuid4()

    websocket = FakeWebSocket()

    manager.connect_customer(
        token_id,
        session_queue_id,
        websocket,
    )

    manager.disconnect_customer(
        token_id,
        session_queue_id,
        websocket,
    )

    assert str(token_id) not in manager.customer_connections

    assert (
        str(session_queue_id)
        not in manager.customer_queue_connections
    )


def test_connection_manager_removes_failed_websocket():
    manager = QueueConnectionManager()

    token_id = uuid4()
    session_queue_id = uuid4()

    websocket = BrokenWebSocket()

    manager.connect_customer(
        token_id,
        session_queue_id,
        websocket,
    )

    asyncio.run(
        manager.broadcast_notification(
            {
                "event": "token.called",
                "session_queue_id": str(session_queue_id),
                "template_id": None,
                "token_id": str(token_id),
                "customer_id": str(uuid4()),
            }
        )
    )

    assert str(token_id) not in manager.customer_connections

    assert (
        str(session_queue_id)
        not in manager.customer_queue_connections
    )


# ------------------------------------------------------------------
# PostgreSQL LISTEN / NOTIFY tests
# ------------------------------------------------------------------


def test_postgres_notification_reaches_independent_listeners(
    test_engine,
    test_session_factory,
):
    raw_connections = []

    try:
        # Open two independent PostgreSQL connections.
        # This simulates separate application workers.
        for _ in range(2):
            raw_connection = test_engine.raw_connection()
            connection = raw_connection.driver_connection

            connection.autocommit = True

            with connection.cursor() as cursor:
                cursor.execute(
                    f"LISTEN {NOTIFICATION_CHANNEL}"
                )

            raw_connections.append(
                (raw_connection, connection)
            )

        business_id = uuid4()
        session_queue_id = uuid4()
        template_id = uuid4()

        with test_session_factory() as db:
            publish_queue_event(
                db,
                event="token.created",
                business_id=business_id,
                session_queue_id=session_queue_id,
                template_id=template_id,
            )

            # PostgreSQL delivers transactional notifications
            # only after the transaction commits.
            db.commit()

        for raw_connection, connection in raw_connections:
            notifications = list(
                connection.notifies(
                    timeout=2,
                    stop_after=1,
                )
            )

            assert len(notifications) == 1

            payload = json.loads(
                notifications[0].payload
            )

            assert payload == {
                "event": "token.created",
                "business_id": str(business_id),
                "session_queue_id": str(session_queue_id),
                "template_id": str(template_id),
                "token_id": None,
                "customer_id": None,
            }

    finally:
        for raw_connection, connection in raw_connections:
            raw_connection.close()

# ------------------------------------------------------------------
# WebSocket exception and message handling tests
# ------------------------------------------------------------------


@pytest.mark.parametrize(
    "error",
    [
        json.JSONDecodeError(
            "Invalid JSON",
            "{",
            0,
        ),
        WebSocketDisconnect(code=1000),
    ],
)
def test_receive_auth_token_handles_invalid_json_or_disconnect(error):
    class BrokenAuthWebSocket:
        async def receive_json(self):
            raise error

    result = asyncio.run(
        websocket_routes._receive_auth_token(
            BrokenAuthWebSocket()
        )
    )

    assert result is None


def test_websocket_responds_to_ping_with_pong():
    class PingWebSocket:
        def __init__(self):
            self.messages = ["ping"]
            self.responses = []

        async def receive_text(self):
            if self.messages:
                return self.messages.pop(0)

            raise WebSocketDisconnect(code=1000)

        async def send_json(self, message):
            self.responses.append(message)

    websocket = PingWebSocket()

    with pytest.raises(WebSocketDisconnect):
        asyncio.run(
            websocket_routes._receive_messages(websocket)
        )

    assert websocket.responses == [
        {
            "type": "pong",
        }
    ]


def test_business_websocket_handles_unexpected_authentication_error(
    monkeypatch,
):
    session_queue_id = uuid4()

    def raise_unexpected_error(token):
        raise RuntimeError("Unexpected authentication failure.")

    monkeypatch.setattr(
        websocket_routes,
        "decode_access_token",
        raise_unexpected_error,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            (
                "/api/v1/ws/business/"
                f"session-queues/{session_queue_id}"
            ),
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-business-token",
                }
            )

            with pytest.raises(WebSocketDisconnect) as error:
                websocket.receive_json()

            assert error.value.code == 1011


def test_public_websocket_handles_unexpected_database_error(
    monkeypatch,
):
    template_id = uuid4()

    def raise_unexpected_error(query):
        raise RuntimeError("Unexpected database failure.")

    db = SimpleNamespace(
        scalar=raise_unexpected_error,
    )

    _mock_session_local(
        monkeypatch,
        db,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/public/queues/{template_id}",
            headers=_websocket_headers(),
        ) as websocket:
            with pytest.raises(WebSocketDisconnect) as error:
                websocket.receive_json()

            assert error.value.code == 1011


def test_customer_websocket_handles_unexpected_authentication_error(
    monkeypatch,
):
    token_id = uuid4()

    def raise_unexpected_error(token):
        raise RuntimeError("Unexpected customer authentication failure.")

    monkeypatch.setattr(
        websocket_routes,
        "get_customer_access_token_payload",
        raise_unexpected_error,
    )

    with TestClient(app) as client:
        with client.websocket_connect(
            f"/api/v1/ws/customer/tokens/{token_id}",
            headers=_websocket_headers(),
        ) as websocket:
            websocket.send_json(
                {
                    "type": "authenticate",
                    "token": "valid-customer-token",
                }
            )

            with pytest.raises(WebSocketDisconnect) as error:
                websocket.receive_json()

            assert error.value.code == 1011