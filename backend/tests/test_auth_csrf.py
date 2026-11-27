
import pytest

from fastapi.testclient import TestClient

from app.db.database import get_db
from main import app
from settings import settings


@pytest.fixture
def client(db):
    def override_get_db():
        yield db

    app.dependency_overrides[get_db] = override_get_db

    try:
        with TestClient(app) as test_client:
            yield test_client
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_refresh_rejects_missing_origin(client):
    response = client.post(
        "/api/v1/auth/refresh",
        headers={
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid request origin."


def test_refresh_rejects_untrusted_origin(client):
    response = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "https://malicious.example.com",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid request origin."


def test_refresh_rejects_missing_custom_header(client):
    response = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
        },
    )

    assert response.status_code == 403
    assert (
        response.json()["detail"]
        == "CSRF protection header is missing or invalid."
    )


def test_refresh_accepts_trusted_origin_and_header(client):
    response = client.post(
        "/api/v1/auth/refresh",
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    # CSRF validation passes. The endpoint then rejects the
    # request because no refresh cookie was provided.
    assert response.status_code == 401
    assert response.json()["detail"] == "Refresh token is missing."


def test_cors_allows_configured_frontend(client):
    response = client.options(
        "/api/v1/auth/refresh",
        headers={
            "Origin": settings.frontend_url.rstrip("/"),
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-requested-with",
        },
    )

    assert response.status_code == 200
    assert (
        response.headers["access-control-allow-origin"]
        == settings.frontend_url.rstrip("/")
    )
    assert (
        response.headers["access-control-allow-credentials"]
        == "true"
    )


def test_cors_rejects_untrusted_origin(client):
    response = client.options(
        "/api/v1/auth/refresh",
        headers={
            "Origin": "https://malicious.example.com",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "x-requested-with",
        },
    )

    assert response.status_code == 400
    assert "access-control-allow-origin" not in response.headers
