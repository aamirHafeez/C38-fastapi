"""Password verification and signed, expiring organizer credentials."""

from datetime import UTC, datetime, timedelta

import jwt
from fastapi import HTTPException
from fastapi.security import OAuth2PasswordBearer
from pwdlib import PasswordHash

from db import settings

oauth2 = OAuth2PasswordBearer(tokenUrl="auth/token")
passwords = PasswordHash.recommended()
# Verify unknown users against a real hash to avoid a fast username lookup oracle.
DUMMY_HASH = passwords.hash("unused-placeholder")
ALGORITHM = "HS256"


def unauthorized() -> HTTPException:
    """Return the same Bearer challenge for all authentication failures."""
    return HTTPException(
        401,
        "Invalid credentials or expired token.",
        headers={"WWW-Authenticate": "Bearer"},
    )


def issue_token(user_id: int) -> str:
    """Bind an organizer ID and expiry to a signed token."""
    now = datetime.now(UTC)
    return jwt.encode(
        {
            "sub": str(user_id),
            "iat": now,
            "exp": now + timedelta(minutes=settings.access_token_minutes),
        },
        settings.jwt_secret.get_secret_value(),
        algorithm=ALGORITHM,
    )


def read_token(token: str) -> int:
    """Reject invalid signatures, incomplete claims and expired credentials."""
    try:
        claims = jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=[ALGORITHM],
            options={"require": ["exp", "iat", "sub"]},
        )
        user_id = int(claims["sub"])
        if not 1 <= user_id <= 2_147_483_647:
            raise ValueError("Invalid organizer ID")
        return user_id
    except (jwt.InvalidTokenError, ValueError, TypeError) as exc:
        raise unauthorized() from exc
