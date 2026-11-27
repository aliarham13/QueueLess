
import uvicorn
from fastapi import FastAPI

from app.api.routes import health
from settings import settings


app = FastAPI(
    title=settings.app_name,
    version=settings.app_version,
    debug=settings.debug,
)

app.include_router(
    health.router,
    prefix=settings.api_prefix,
    tags=["Health"],
)


if __name__ == "__main__":
    uvicorn.run(
        "main:app",
        host="127.0.0.1",
        port=8000,
        reload=True,
    )
