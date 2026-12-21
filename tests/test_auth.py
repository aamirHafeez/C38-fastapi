"""Authentication flows and access boundaries."""

from datetime import UTC, datetime, timedelta

import jwt
import pytest
from fastapi import HTTPException

from db import settings
from security import issue_token, read_token


async def test_login(client, event):
    """Only valid credentials produce a usable token."""
    valid = {"username": "tester", "password": "local-test-password"}
    for data in [{**valid, "username": "unknown"}, {**valid, "password": "incorrect"}]:
        error = await client.post("/auth/token", data=data)
        assert error.status_code == 401
        assert error.headers["www-authenticate"] == "Bearer"
    result = await client.post("/auth/token", data=valid)
    assert result.status_code == 200 and result.json()["token_type"] == "bearer"
    auth = {"Authorization": "Bearer " + result.json()["access_token"]}
    assert (await client.post("/events", json=event, headers=auth)).status_code == 201


def test_expired_token():
    """An expired token fails even when its signature and subject are valid."""
    now = datetime.now(UTC)
    claims = {
        "sub": "1",
        "iat": now - timedelta(hours=1),
        "exp": now - timedelta(seconds=1),
    }
    expired = jwt.encode(
        claims, settings.jwt_secret.get_secret_value(), algorithm="HS256"
    )
    with pytest.raises(HTTPException) as error:
        read_token(expired)
    assert error.value.status_code == 401


async def test_access_control(client, event, event_url):
    """Event maintenance, personal information and cancellations require login."""
    for token in ["", "Bearer invalid", f"Bearer {issue_token(999)}"]:
        headers = {"Authorization": token} if token else {}
        for method, url, body in [
            ("POST", "/events", event),
            ("PUT", event_url, event),
            ("DELETE", event_url, None),
            ("GET", event_url + "/registrations", None),
            ("DELETE", "/registrations/1", None),
        ]:
            result = await client.request(method, url, headers=headers, json=body)
            assert result.status_code == 401
            assert result.headers["www-authenticate"] == "Bearer"
    assert (await client.get(event_url)).status_code == 200
