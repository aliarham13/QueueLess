import asyncio
import json
import logging
from uuid import UUID

from fastapi import (
    APIRouter,
    HTTPException,
    WebSocket,
    WebSocketDisconnect,
)
from sqlalchemy import select

from app.api.dependencies import (
    decode_access_token,
    get_business_from_user,
    get_customer_access_token_payload,
    get_customer_from_payload,
    get_user_from_payload,
)
from app.db.database import SessionLocal
from app.db.models.business import Business
from app.db.models.queue import QueueTemplate, SessionQueue
from app.db.models.token import Token
from app.services.realtime import queue_connection_manager
from settings import settings


router = APIRouter()

logger = logging.getLogger(__name__)

AUTH_TIMEOUT_SECONDS = 10


def _valid_origin(
    websocket: WebSocket,
) -> bool:
    origin = websocket.headers.get("origin")

    return (
        origin is not None
        and origin.rstrip("/")
        == settings.frontend_url.rstrip("/")
    )


async def _receive_auth_token(
    websocket: WebSocket,
) -> str | None:
    try:
        message = await asyncio.wait_for(
            websocket.receive_json(),
            timeout=AUTH_TIMEOUT_SECONDS,
        )

    except asyncio.TimeoutError:
        await websocket.close(code=4408)
        return None

    except (
        json.JSONDecodeError,
        WebSocketDisconnect,
    ):
        return None

    if (
        not isinstance(message, dict)
        or message.get("type") != "authenticate"
        or not isinstance(message.get("token"), str)
        or not message["token"].strip()
    ):
        await websocket.close(code=4401)
        return None

    return message["token"]


async def _receive_messages(
    websocket: WebSocket,
) -> None:
    while True:
        message = await websocket.receive_text()

        if message == "ping":
            await websocket.send_json(
                {
                    "type": "pong",
                }
            )


@router.websocket(
    "/ws/business/session-queues/{session_queue_id}"
)
async def business_queue_websocket(
    websocket: WebSocket,
    session_queue_id: UUID,
) -> None:
    if not _valid_origin(websocket):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    token = await _receive_auth_token(websocket)

    if token is None:
        return

    try:
        with SessionLocal() as db:
            payload = decode_access_token(token)

            current_user = get_user_from_payload(
                payload,
                db,
            )

            business = get_business_from_user(
                current_user,
                db,
            )

            session_queue = db.scalar(
                select(SessionQueue).where(
                    SessionQueue.id == session_queue_id,
                    SessionQueue.business_id == business.id,
                )
            )

            if session_queue is None:
                await websocket.close(code=4403)
                return

    except HTTPException:
        await websocket.close(code=4401)
        return

    except Exception:
        logger.exception(
            "Business WebSocket authentication or database operation failed."
        )
        await websocket.close(code=1011)
        return

    queue_connection_manager.connect_business(
        session_queue_id,
        websocket,
    )

    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": "business",
                "session_queue_id": str(session_queue_id),
            }
        )

        await _receive_messages(websocket)

    except WebSocketDisconnect:
        pass

    finally:
        queue_connection_manager.disconnect_business(
            session_queue_id,
            websocket,
        )


@router.websocket(
    "/ws/public/queues/{template_id}"
)
async def public_queue_websocket(
    websocket: WebSocket,
    template_id: UUID,
) -> None:
    if not _valid_origin(websocket):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    try:
        with SessionLocal() as db:
            template = db.scalar(
                select(QueueTemplate).where(
                    QueueTemplate.id == template_id,
                    QueueTemplate.is_active.is_(True),
                    QueueTemplate.deactivated_at.is_(None),
                    QueueTemplate.revoked_at.is_(None),
                )
            )

            if template is None:
                await websocket.close(code=4404)
                return

            business = db.get(
                Business,
                template.business_id,
            )

            if business is None or not business.is_active:
                await websocket.close(code=4404)
                return

    except Exception:
        logger.exception(
            "Public WebSocket validation failed."
        )
        await websocket.close(code=1011)
        return

    queue_connection_manager.connect_public(
        template_id,
        websocket,
    )

    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": "public",
                "template_id": str(template_id),
            }
        )

        await _receive_messages(websocket)

    except WebSocketDisconnect:
        pass

    finally:
        queue_connection_manager.disconnect_public(
            template_id,
            websocket,
        )


@router.websocket(
    "/ws/customer/tokens/{token_id}"
)
async def customer_token_websocket(
    websocket: WebSocket,
    token_id: UUID,
) -> None:
    if not _valid_origin(websocket):
        await websocket.close(code=1008)
        return

    await websocket.accept()

    auth_token = await _receive_auth_token(websocket)

    if auth_token is None:
        return

    try:
        with SessionLocal() as db:
            payload = get_customer_access_token_payload(
                auth_token
            )

            customer = get_customer_from_payload(
                payload,
                db,
            )

            queue_token = db.scalar(
                select(Token).where(
                    Token.id == token_id,
                    Token.customer_id == customer.id,
                )
            )

            if queue_token is None:
                await websocket.close(code=4403)
                return

            session_queue_id = queue_token.session_queue_id

    except HTTPException:
        await websocket.close(code=4401)
        return

    except Exception:
        logger.exception(
            "Customer WebSocket authentication or database operation failed."
        )
        await websocket.close(code=1011)
        return

    queue_connection_manager.connect_customer(
        token_id,
        session_queue_id,
        websocket,
    )

    try:
        await websocket.send_json(
            {
                "type": "connected",
                "channel": "customer",
                "token_id": str(token_id),
            }
        )

        await _receive_messages(websocket)

    except WebSocketDisconnect:
        pass

    finally:
        queue_connection_manager.disconnect_customer(
            token_id,
            session_queue_id,
            websocket,
        )