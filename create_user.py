"""Provision an organizer locally without shipping shared credentials."""

import asyncio
from getpass import getpass

from sqlalchemy.exc import IntegrityError
from starlette.concurrency import run_in_threadpool

from db import SessionFactory, create_tables, engine
from models import Organizer
from security import passwords


async def create_organizer(username: str, password: str) -> None:
    """Create a single account and let PostgreSQL enforce username uniqueness."""
    if not 1 <= len(username.strip()) <= 64 or len(password.strip()) < 12:
        raise ValueError(
            "Use a username of 1–64 characters and a password of at least 12."
        )
    await create_tables()
    encoded = await run_in_threadpool(passwords.hash, password)
    async with SessionFactory.begin() as db:
        db.add(Organizer(username=username.strip(), password_hash=encoded))


async def main() -> None:
    """Read credentials without echoing passwords or storing them in shell history."""
    username = input("Organizer username: ")
    password = getpass("Password (at least 12 characters): ")
    if password != getpass("Repeat password: "):
        raise SystemExit("Passwords do not match.")
    try:
        await create_organizer(username, password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc
    except IntegrityError as exc:
        raise SystemExit("That username is already taken.") from exc
    finally:
        await engine.dispose()
    print("Organizer created. Sign in on the home page or at /docs.")


if __name__ == "__main__":
    asyncio.run(main())
