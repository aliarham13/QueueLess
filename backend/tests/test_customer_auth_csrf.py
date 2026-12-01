def test_customer_refresh_rejects_invalid_origin(
    customer_client,
):
    response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "https://attacker.example.com",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == "Invalid request origin."


def test_customer_refresh_rejects_missing_csrf_header(
    customer_client,
):
    response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "http://localhost:3000",
        },
    )

    assert response.status_code == 403
    assert response.json()["detail"] == (
        "CSRF protection header is missing or invalid."
    )


def test_customer_refresh_accepts_csrf_headers(
    customer_client,
):
    response = customer_client.post(
        "/api/v1/customers/auth/refresh",
        headers={
            "Origin": "http://localhost:3000",
            "X-Requested-With": "XMLHttpRequest",
        },
    )

    # CSRF checks pass; the endpoint then rejects the missing cookie.
    assert response.status_code == 401
    assert response.json()["detail"] == "Refresh token is missing."