"""Business rules and asynchronous database operations for Acme Events."""

from typing import Annotated

from fastapi import Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.concurrency import run_in_threadpool

import models
import schemas
import security
from db import Database


async def login(db: AsyncSession, username: str, password: str) -> schemas.Token:
    """Validate an organizer without blocking the event loop on Argon2."""
    if "\x00" in username or len(username) > 64:
        raise security.unauthorized()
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


async def list_events(
    db: AsyncSession, filters: schemas.EventQuery
) -> list[models.Event]:
    """List events in chronological order, resolving ties by ID."""
    statement = select(models.Event).order_by(models.Event.date, models.Event.id)
    if filters.title is not None:
        statement = statement.where(
            models.Event.title.icontains(filters.title, autoescape=True)
        )
    if filters.date is not None:
        statement = statement.where(models.Event.date == filters.date)
    return list(await db.scalars(statement.offset(filters.skip).limit(filters.limit)))


async def create_event(db: AsyncSession, data: schemas.EventCreate) -> models.Event:
    """Save a validated event and return its generated ID."""
    event = models.Event(**data.model_dump())
    db.add(event)
    await db.flush()
    await db.refresh(event, ["registered_count"])
    await db.commit()
    return event


async def update_event(
    db: AsyncSession, event_id: int, data: schemas.EventUpdate
) -> models.Event:
    """Replace editable fields under a row lock."""
    event = await get_event(db, event_id, lock=True)
    if data.max_capacity < await count_registrations(db, event_id):
        raise HTTPException(409, "Capacity cannot be less than the current attendance.")
    for key, value in data.model_dump().items():
        setattr(event, key, value)
    await db.flush()
    await db.refresh(event, ["registered_count"])
    await db.commit()
    return event


async def delete_event(db: AsyncSession, event_id: int) -> None:
    """Remove an existing event and its dependent data."""
    event = await get_event(db, event_id, lock=True)
    await db.delete(event)
    await db.commit()


async def count_registrations(db: AsyncSession, event_id: int) -> int:
    """Read the latest seat count after acquiring the event lock."""
    query = (
        select(func.count())
        .select_from(models.Registration)
        .where(models.Registration.event_id == event_id)
    )
    return (await db.scalar(query)) or 0


async def register(
    db: AsyncSession, event_id: int, data: schemas.RegistrationCreate
) -> models.Registration:
    """Reserve a seat atomically, even when two requests compete for the last one."""
    # Wait for the previous writer, then count in a NEW statement. At PostgreSQL's
    # READ COMMITTED isolation level the locking query itself can see an old count.
    event = await get_event(db, event_id, lock=True)
    existing = await db.scalar(
        select(models.Registration.id).where(
            models.Registration.event_id == event_id,
            models.Registration.employee_email == data.employee_email,
        )
    )
    if existing is not None:
        raise HTTPException(409, "This employee is already registered.")
    if await count_registrations(db, event_id) >= event.max_capacity:
        raise HTTPException(409, "This event is at capacity.")
    registration = models.Registration(event_id=event_id, **data.model_dump())
    db.add(registration)
    try:
        await db.commit()
    except IntegrityError as exc:
        await db.rollback()
        if getattr(exc.orig, "sqlstate", None) == "23505":
            raise HTTPException(409, "This employee is already registered.") from exc
        raise
    return registration


async def list_registrations(
    db: AsyncSession, event_id: int, page: schemas.Page
) -> list[models.Registration]:
    """Distinguish a missing event from one with an empty roster."""
    await get_event(db, event_id)
    query = (
        select(models.Registration)
        .where(models.Registration.event_id == event_id)
        .order_by(models.Registration.id)
        .offset(page.skip)
        .limit(page.limit)
    )
    return list(await db.scalars(query))


async def cancel_registration(db: AsyncSession, registration_id: int) -> None:
    """Remove one reservation, freeing its seat for another employee."""
    registration = await db.get(
        models.Registration, registration_id, with_for_update=True
    )
    if registration is None:
        raise HTTPException(404, "Registration not found.")
    await db.delete(registration)
    await db.commit()
