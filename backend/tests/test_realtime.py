import asyncio
import json
import queue
import threading
from types import SimpleNamespace

import pytest
from uuid import uuid4
import main
from app.services import realtime
from main import app
from settings import settings


class FakeCursor:
    def __init__(self, started_event):
        self.started_event = started_event
        self.executed_queries = []

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc_value, traceback):
        return False

    def execute(self, query):
        self.executed_queries.append(query)
        self.started_event.set()


class FakeConnection:
    def __init__(
        self,
        started_event,
        notifications=None,
        stop_event=None,
        fail_on_notifications=False,
    ):
        self.started_event = started_event
        self.notifications = notifications or queue.Queue()
        self.stop_event = stop_event
        self.fail_on_notifications = fail_on_notifications
        self.autocommit = False
        self.closed = False
        self.cursor_instance = FakeCursor(started_event)

    def cursor(self):
        return self.cursor_instance

    def notifies(
        self,
        timeout=1,
        stop_after=None,
    ):
        if self.fail_on_notifications:
            raise ConnectionError(
                "Simulated PostgreSQL connection failure."
            )

        try:
            notification = self.notifications.get(
                timeout=timeout,
            )

            yield notification

        except queue.Empty:
            if self.stop_event is not None:
                self.stop_event.set()

    def close(self):
        self.closed = True


class FakeRawConnection:
    def __init__(self, driver_connection):
        self.driver_connection = driver_connection
        self.closed = False

    def close(self):
        self.closed = True
        self.driver_connection.close()


class ImmediateRetryStopEvent:
    """
    Stop-event implementation for testing reconnection
    without waiting for the real two-second retry delay.
    """

    def __init__(self):
        self.stopped = False
        self.wait_calls = 0

    def is_set(self):
        return self.stopped

    def set(self):
        self.stopped = True

    def wait(self, timeout=None):
        self.wait_calls += 1
        return self.stopped


# ------------------------------------------------------------------
# Listener startup
# ------------------------------------------------------------------


def test_listener_starts_and_subscribes_to_postgres(
    monkeypatch,
):
    started_event = threading.Event()
    stop_event = threading.Event()

    connection = FakeConnection(
        started_event=started_event,
    )

    raw_connection = FakeRawConnection(
        connection,
    )

    monkeypatch.setattr(
        realtime.engine,
        "raw_connection",
        lambda: raw_connection,
    )

    event_loop = asyncio.new_event_loop()

    try:
        listener_thread = threading.Thread(
            target=realtime.listen_for_queue_events,
            args=(
                stop_event,
                event_loop,
            ),
        )

        listener_thread.start()

        assert started_event.wait(timeout=2)

        assert connection.autocommit is True

        assert connection.cursor_instance.executed_queries == [
            f"LISTEN {realtime.NOTIFICATION_CHANNEL}"
        ]

        stop_event.set()

        listener_thread.join(timeout=3)

        assert not listener_thread.is_alive()
        assert raw_connection.closed
        assert connection.closed

    finally:
        stop_event.set()
        event_loop.close()


# ------------------------------------------------------------------
# Notification delivery to the application event loop
# ------------------------------------------------------------------


def test_listener_forwards_notification_to_event_loop(
    monkeypatch,
):
    async def run_test():
        started_event = threading.Event()
        stop_event = threading.Event()

        notifications = queue.Queue()

        connection = FakeConnection(
            started_event=started_event,
            notifications=notifications,
        )

        raw_connection = FakeRawConnection(
            connection,
        )

        monkeypatch.setattr(
            realtime.engine,
            "raw_connection",
            lambda: raw_connection,
        )

        received_payloads = []
        notification_received = asyncio.Event()

        async def mock_broadcast(payload):
            received_payloads.append(payload)
            notification_received.set()

        monkeypatch.setattr(
            realtime.queue_connection_manager,
            "broadcast_notification",
            mock_broadcast,
        )

        event_loop = asyncio.get_running_loop()

        listener_thread = threading.Thread(
            target=realtime.listen_for_queue_events,
            args=(
                stop_event,
                event_loop,
            ),
        )

        listener_thread.start()

        assert await asyncio.to_thread(
            started_event.wait,
            2,
        )

        payload = {
            "event": "token.created",
            "business_id": "business-123",
            "session_queue_id": "session-queue-123",
            "template_id": "template-123",
            "token_id": None,
            "customer_id": None,
        }

        notifications.put(
            SimpleNamespace(
                payload=json.dumps(payload),
            )
        )

        await asyncio.wait_for(
            notification_received.wait(),
            timeout=3,
        )

        assert received_payloads == [payload]

        stop_event.set()

        await asyncio.to_thread(
            listener_thread.join,
            3,
        )

        assert not listener_thread.is_alive()
        assert raw_connection.closed

    asyncio.run(run_test())


# ------------------------------------------------------------------
# PostgreSQL connection failure and reconnection
# ------------------------------------------------------------------


def test_listener_reconnects_after_connection_failure(
    monkeypatch,
):
    started_events = [
        threading.Event(),
        threading.Event(),
    ]

    stop_event = ImmediateRetryStopEvent()

    failed_connection = FakeConnection(
        started_event=started_events[0],
        fail_on_notifications=True,
    )

    recovered_connection = FakeConnection(
        started_event=started_events[1],
        stop_event=stop_event,
    )

    raw_connections = [
        FakeRawConnection(failed_connection),
        FakeRawConnection(recovered_connection),
    ]

    connection_count = 0

    def get_raw_connection():
        nonlocal connection_count

        connection = raw_connections[connection_count]
        connection_count += 1

        return connection

    monkeypatch.setattr(
        realtime.engine,
        "raw_connection",
        get_raw_connection,
    )

    event_loop = asyncio.new_event_loop()

    try:
        listener_thread = threading.Thread(
            target=realtime.listen_for_queue_events,
            args=(
                stop_event,
                event_loop,
            ),
        )

        listener_thread.start()

        listener_thread.join(timeout=3)

        assert not listener_thread.is_alive()

        assert connection_count == 2
        assert stop_event.wait_calls == 1

        assert failed_connection.closed
        assert recovered_connection.closed

        assert raw_connections[0].closed
        assert raw_connections[1].closed

        assert started_events[0].is_set()
        assert started_events[1].is_set()

    finally:
        stop_event.set()
        event_loop.close()


# ------------------------------------------------------------------
# Graceful listener shutdown
# ------------------------------------------------------------------


def test_listener_stops_gracefully(
    monkeypatch,
):
    started_event = threading.Event()
    stop_event = threading.Event()

    connection = FakeConnection(
        started_event=started_event,
    )

    raw_connection = FakeRawConnection(
        connection,
    )

    monkeypatch.setattr(
        realtime.engine,
        "raw_connection",
        lambda: raw_connection,
    )

    event_loop = asyncio.new_event_loop()

    try:
        listener_thread = threading.Thread(
            target=realtime.listen_for_queue_events,
            args=(
                stop_event,
                event_loop,
            ),
        )

        listener_thread.start()

        assert started_event.wait(timeout=2)

        stop_event.set()

        listener_thread.join(timeout=3)

        assert not listener_thread.is_alive()
        assert raw_connection.closed
        assert connection.closed

    finally:
        stop_event.set()
        event_loop.close()


# ------------------------------------------------------------------
# FastAPI lifespan shutdown
# ------------------------------------------------------------------


def test_fastapi_lifespan_stops_realtime_listener(
    monkeypatch,
):
    async def run_test():
        listener_started = threading.Event()
        listener_stopped = threading.Event()

        def mock_listener(
            stop_event,
            event_loop,
        ):
            listener_started.set()

            while not stop_event.wait(timeout=0.05):
                pass

            listener_stopped.set()

        monkeypatch.setattr(
            main,
            "listen_for_queue_events",
            mock_listener,
        )

        monkeypatch.setattr(
            settings,
            "queue_realtime_enabled",
            True,
        )

        monkeypatch.setattr(
            settings,
            "session_scheduler_enabled",
            False,
        )

        async with main.lifespan(app):
            assert await asyncio.to_thread(
                listener_started.wait,
                2,
            )

            assert not listener_stopped.is_set()

        assert listener_stopped.is_set()

    asyncio.run(run_test())

def test_postgres_notification_reaches_public_websocket(
    monkeypatch,
    test_engine,
    test_session_factory,
):
    async def run_test():
        listener_started = threading.Event()
        notification_received = asyncio.Event()
        stop_event = threading.Event()

        manager = realtime.QueueConnectionManager()

        monkeypatch.setattr(
            realtime,
            "engine",
            test_engine,
        )

        monkeypatch.setattr(
            realtime,
            "queue_connection_manager",
            manager,
        )

        original_info = realtime.logger.info

        def mock_logger_info(message, *args, **kwargs):
            if "listener started" in message:
                listener_started.set()

            original_info(message, *args, **kwargs)

        monkeypatch.setattr(
            realtime.logger,
            "info",
            mock_logger_info,
        )

        class TestWebSocket:
            def __init__(self):
                self.messages = []

            async def send_json(self, message):
                self.messages.append(message)
                notification_received.set()

        template_id = uuid4()

        public_socket = TestWebSocket()
        business_socket = TestWebSocket()
        customer_socket = TestWebSocket()

        manager.connect_public(
            template_id,
            public_socket,
        )

        manager.connect_business(
            uuid4(),
            business_socket,
        )

        manager.connect_customer(
            uuid4(),
            uuid4(),
            customer_socket,
        )

        listener_thread = threading.Thread(
            target=realtime.listen_for_queue_events,
            args=(
                stop_event,
                asyncio.get_running_loop(),
            ),
        )

        listener_thread.start()

        try:
            assert await asyncio.to_thread(
                listener_started.wait,
                5,
            ), "PostgreSQL listener did not start."

            db = test_session_factory()

            try:
                realtime.publish_queue_event(
                    db,
                    event="queue.updated",
                    business_id=uuid4(),
                    session_queue_id=None,
                    template_id=template_id,
                )

                db.commit()

            finally:
                db.close()

            await asyncio.wait_for(
                notification_received.wait(),
                timeout=5,
            )

            assert public_socket.messages == [
                {
                    "type": "queue.updated",
                    "template_id": str(template_id),
                    "event": "queue.updated",
                }
            ]

            assert business_socket.messages == []
            assert customer_socket.messages == []

        finally:
            stop_event.set()

            await asyncio.to_thread(
                listener_thread.join,
                3,
            )

        assert not listener_thread.is_alive()

    asyncio.run(run_test())