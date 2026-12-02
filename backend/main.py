import asyncio
import uvicorn

from contextlib import asynccontextmanager
from threading import Event

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.services import audit as audit_service
from app.services.realtime import listen_for_queue_events
from app.api.routes import (
    auth,
    health,
    business,
    queue,
    customer_auth,
    websocket,
    audit,
)
from app.services.session_scheduler import run_session_scheduler
from settings import settings


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler_task = None
    listener_task = None
    listener_stop_event = Event()

    if settings.session_scheduler_enabled:
        scheduler_task = asyncio.create_task(
            run_session_scheduler(),
            name="queue-session-scheduler",
        )

    if settings.queue_realtime_enabled:
        listener_task = asyncio.create_task(
            asyncio.to_thread(
                listen_for_queue_events,
                listener_stop_event,
                asyncio.get_running_loop(),
            ),
            name="queue-realtime-listener",
        )

    try:
        yield

    finally:
        if listener_task is not None:
            listener_stop_event.set()
            await listener_task

        if scheduler_task is not None:
            scheduler_task.cancel()

            try:
                await scheduler_task

            except asyncio.CancelledError:
                pass


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
    lifespan=lifespan,
)


app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        settings.frontend_url.rstrip("/"),
    ],
    allow_credentials=True,
    allow_methods=[
        "GET",
        "POST",
        "PATCH",
    ],
    allow_headers=[
        "Authorization",
        "Content-Type",
        "X-Requested-With",
    ],
)


app.include_router(
    health.router,
    prefix=settings.api_prefix,
    tags=["Health"],
)

app.include_router(
    auth.router,
    prefix=f"{settings.api_prefix}/auth",
    tags=["Authentication"],
)

app.include_router(
    customer_auth.router,
    prefix=f"{settings.api_prefix}/customers/auth",
    tags=["Customer Authentication"],
)

app.include_router(
    business.router,
    prefix=f"{settings.api_prefix}/businesses",
    tags=["Business"],
)

app.include_router(
    queue.router,
    prefix=f"{settings.api_prefix}/queues",
    tags=["Queues"],
)

app.include_router(
    websocket.router,
    prefix=settings.api_prefix,
    tags=["WebSocket"],
)

app.include_router(
    audit.router,
    prefix=f"{settings.api_prefix}/audit-logs",
    tags=["Audit Logs"],
)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )