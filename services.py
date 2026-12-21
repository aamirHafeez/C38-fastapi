"""Business rules and asynchronous database operations for Acme Events."""

from typing import Annotated

from fastapi import Depends, HTTPException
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


async def get_event(
    db: AsyncSession, event_id: int, *, lock: bool = False
) -> models.Event:
    """Find an event, optionally serializing modifications on its row."""
    event = await db.get(models.Event, event_id, with_for_update=lock)
    if event is None:
        raise HTTPException(404, "Event not found.")
    return event


async def list_events(db: AsyncSession) -> list[models.Event]:
    """List events in chronological order, resolving ties by ID."""
    statement = select(models.Event).order_by(models.Event.date, models.Event.id)
    return list(await db.scalars(statement))


async def create_event(db: AsyncSession, data: schemas.EventCreate) -> models.Event:
    """Save a validated event and return its generated ID."""
    event = models.Event(**data.model_dump())
    db.add(event)
    await db.commit()
    return event


async def update_event(
    db: AsyncSession, event_id: int, data: schemas.EventUpdate
) -> models.Event:
    """Replace editable fields under a row lock."""
    event = await get_event(db, event_id, lock=True)
    for key, value in data.model_dump().items():
        setattr(event, key, value)
    await db.commit()
    return event


async def delete_event(db: AsyncSession, event_id: int) -> None:
    """Remove an existing event and its dependent data."""
    event = await get_event(db, event_id, lock=True)
    await db.delete(event)
    await db.commit()
