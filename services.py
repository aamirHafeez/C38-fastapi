"""Business rules and asynchronous database operations for Acme Events."""

from typing import Annotated

from fastapi import Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

import models
import schemas
import security
from db import Database


async def login(db: AsyncSession, username: str, password: str) -> schemas.Token:
    """Validate an organizer without blocking the event loop on Argon2."""
    organizer = await db.scalar(
        select(models.Organizer).where(models.Organizer.username == username.strip())
    )
    encoded = organizer.password_hash if organizer else security.DUMMY_HASH
    valid = await run_in_threadpool(security.passwords.verify, password, encoded)
    if not valid or organizer is None:
        raise security.unauthorized()
    return schemas.Token(access_token=security.issue_token(organizer.id))


async def require_organizer(
    db: Database, token: Annotated[str, Depends(security.oauth2)]
) -> models.Organizer:
    """Verify the bearer token and make sure the account still exists."""
    organizer = await db.get(models.Organizer, security.read_token(token))
    if organizer is None:
        raise security.unauthorized()
    return organizer
