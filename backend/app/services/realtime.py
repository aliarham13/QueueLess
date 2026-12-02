import asyncio
import json
import logging
from collections import defaultdict
from concurrent.futures import TimeoutError
from threading import Event
from typing import Any
from uuid import UUID

from fastapi import WebSocket
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.db.database import engine


logger = logging.getLogger(__name__)

NOTIFICATION_CHANNEL = "queueless_queue_events"


class QueueConnectionManager:
    def __init__(self):
        self.business_connections: dict[
            str,
            set[WebSocket],
        ] = defaultdict(set)

        self.public_connections: dict[
            str,
            set[WebSocket],
        ] = defaultdict(set)

        self.customer_connections: dict[
            str,
            set[WebSocket],
        ] = defaultdict(set)

        self.customer_queue_connections: dict[
            str,
            set[WebSocket],
        ] = defaultdict(set)

    def connect_business(
        self,
        session_queue_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self.business_connections[
            str(session_queue_id)
        ].add(websocket)

    def connect_public(
        self,
        template_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self.public_connections[
            str(template_id)
        ].add(websocket)

    def connect_customer(
        self,
        token_id: UUID,
        session_queue_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self.customer_connections[
            str(token_id)
        ].add(websocket)

        self.customer_queue_connections[
            str(session_queue_id)
        ].add(websocket)

    def disconnect_business(
        self,
        session_queue_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self._disconnect(
            self.business_connections,
            str(session_queue_id),
            websocket,
        )

    def disconnect_public(
        self,
        template_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self._disconnect(
            self.public_connections,
            str(template_id),
            websocket,
        )

    def disconnect_customer(
        self,
        token_id: UUID,
        session_queue_id: UUID,
        websocket: WebSocket,
    ) -> None:
        self._disconnect(
            self.customer_connections,
            str(token_id),
            websocket,
        )

        self._disconnect(
            self.customer_queue_connections,
            str(session_queue_id),
            websocket,
        )

    @staticmethod
    def _disconnect(
        connections: dict[str, set[WebSocket]],
        key: str,
        websocket: WebSocket,
    ) -> None:
        clients = connections.get(key)

        if clients is None:
            return

        clients.discard(websocket)

        if not clients:
            connections.pop(key, None)

    async def _send_to_connections(
        self,
        connections: set[WebSocket],
        message: dict[str, Any],
    ) -> None:
        clients = tuple(connections)

        if not clients:
            return

        results = await asyncio.gather(
            *(
                websocket.send_json(message)
                for websocket in clients
            ),
            return_exceptions=True,
        )

        for websocket, result in zip(clients, results):
            if isinstance(result, BaseException):
                self._remove_websocket(websocket)

                logger.debug(
                    "Removed a disconnected WebSocket client."
                )

    def _remove_websocket(
        self,
        websocket: WebSocket,
    ) -> None:
        for connection_groups in (
            self.business_connections,
            self.public_connections,
            self.customer_connections,
            self.customer_queue_connections,
        ):
            for key, clients in list(
                connection_groups.items()
            ):
                clients.discard(websocket)

                if not clients:
                    connection_groups.pop(key, None)

    async def broadcast_notification(
        self,
        payload: dict[str, Any],
    ) -> None:
        session_queue_id = payload.get("session_queue_id")
        template_id = payload.get("template_id")
        token_id = payload.get("token_id")
        customer_id = payload.get("customer_id")
        event = payload.get("event")

        if session_queue_id:
            await self._send_to_connections(
                self.business_connections.get(
                    session_queue_id,
                    set(),
                ),
                {
                    "type": "queue.updated",
                    "session_queue_id": session_queue_id,
                    "event": event,
                },
            )

            await self._send_to_connections(
                self.customer_queue_connections.get(
                    session_queue_id,
                    set(),
                ),
                {
                    "type": "queue.updated",
                    "session_queue_id": session_queue_id,
                    "event": event,
                },
            )

        if template_id:
            await self._send_to_connections(
                self.public_connections.get(
                    template_id,
                    set(),
                ),
                {
                    "type": "queue.updated",
                    "template_id": template_id,
                    "event": event,
                },
            )

        if token_id and customer_id:
            await self._send_to_connections(
                self.customer_connections.get(
                    token_id,
                    set(),
                ),
                {
                    "type": "token.updated",
                    "token_id": token_id,
                    "event": event,
                },
            )


queue_connection_manager = QueueConnectionManager()


def publish_queue_event(
    db: Session,
    *,
    event: str,
    business_id: UUID,
    session_queue_id: UUID | None,
    template_id: UUID,
    token_id: UUID | None = None,
    customer_id: UUID | None = None,
) -> None:
    payload = {
        "event": event,
        "business_id": str(business_id),
        "session_queue_id": (
            str(session_queue_id)
            if session_queue_id is not None
            else None
        ),
        "template_id": str(template_id),
        "token_id": str(token_id) if token_id is not None else None,
        "customer_id": str(customer_id) if customer_id is not None else None,
    }

    db.execute(
        text("SELECT pg_notify(:channel, :payload)"),
        {
            "channel": NOTIFICATION_CHANNEL,
            "payload": json.dumps(payload, separators=(",", ":")),
        },
    )


def listen_for_queue_events(
    stop_event: Event,
    event_loop: asyncio.AbstractEventLoop,
) -> None:
    while not stop_event.is_set():
        raw_connection = None
        connection = None
        original_autocommit = None

        try:
            raw_connection = engine.raw_connection()

            connection = raw_connection.driver_connection
            original_autocommit = connection.autocommit
            connection.autocommit = True

            with connection.cursor() as cursor:
                cursor.execute(
                    f"LISTEN {NOTIFICATION_CHANNEL}"
                )

            logger.info(
                "PostgreSQL queue notification listener started."
            )

            while not stop_event.is_set():
                notifications = connection.notifies(
                    timeout=1,
                    stop_after=1,
                )

                for notification in notifications:
                    if stop_event.is_set():
                        break

                    try:
                        payload = json.loads(
                            notification.payload
                        )

                        if not isinstance(payload, dict):
                            logger.warning(
                                "Ignoring an invalid queue notification payload."
                            )
                            continue

                        future = asyncio.run_coroutine_threadsafe(
                            queue_connection_manager.broadcast_notification(
                                payload
                            ),
                            event_loop,
                        )

                        future.result(timeout=10)

                    except (
                        json.JSONDecodeError,
                        ValueError,
                    ):
                        logger.exception(
                            "Received an invalid queue notification."
                        )

                    except TimeoutError:
                        logger.exception(
                            "Queue notification broadcast timed out."
                        )

                    except RuntimeError:
                        if not stop_event.is_set():
                            logger.exception(
                                "Could not schedule a queue notification "
                                "on the application event loop."
                            )

                    except Exception:
                        logger.exception(
                            "Failed to broadcast a queue notification."
                        )

        except Exception:
            if not stop_event.is_set():
                logger.exception(
                    "PostgreSQL notification listener failed. "
                    "Retrying in 2 seconds."
                )

                stop_event.wait(2)

        finally:
            if raw_connection is not None:
                if (
                    connection is not None
                    and original_autocommit is not None
                ):
                    try:
                        connection.autocommit = original_autocommit
                    except Exception:
                        logger.exception(
                            "Could not restore PostgreSQL connection "
                            "autocommit state. Invalidating connection."
                        )

                        raw_connection.invalidate()

                raw_connection.close()

    logger.info(
        "PostgreSQL queue notification listener stopped."
    )