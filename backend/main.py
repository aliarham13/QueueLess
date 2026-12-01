import uvicorn
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.routes import auth, health, business, queue, customer_auth
from settings import settings


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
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


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )