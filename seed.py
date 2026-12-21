"""Add a small, optional event calendar to an empty local installation."""

import asyncio
from datetime import date, timedelta

from sqlalchemy import select

from db import SessionFactory, create_tables, engine
from models import Event, Registration

# Day offset, title, venue, description, seats, bookings.
EXAMPLES = [
    (
        3,
        "Spring product launch",
        "Main auditorium",
        "Meet the team behind our new workspace and try out the first release. The product team will take questions after the demo.",
        80,
        54,
    ),
    (
        5,
        "Python API workshop",
        "Innovation lab · Floor 3",
        "Bring your laptop and build a small FastAPI service with the platform team. We'll cover validation, async queries and testing.",
        24,
        20,
    ),
    (
        8,
        "Team trail day",
        "Pine Ridge trailhead",
        "Join a guided walk through the hills and a picnic at the overlook. Bring water and wear comfortable shoes.",
        36,
        18,
    ),
    (
        11,
        "Design systems meetup",
        "Studio B · Floor 2",
        "Pair up to review a component and improve its accessibility. Bring a design question for the group.",
        18,
        10,
    ),
    (
        15,
        "Doubles tournament",
        "Riverside tennis courts",
        "Play a friendly round of doubles. We'll match partners at check-in and provide rackets.",
        16,
        16,
    ),
    (
        19,
        "Coffee with leadership",
        "The Commons",
        "Share feedback and ask the leadership team questions in a small, informal group.",
        15,
        8,
    ),
]


async def seed() -> None:
    """Insert fictional records in one transaction and leave existing calendars alone."""
    await create_tables()
    async with SessionFactory.begin() as db:
        if await db.scalar(select(Event.id).limit(1)) is not None:
            print("Calendar already contains events. No changes made.")
            return
        for days, title, location, description, capacity, bookings in EXAMPLES:
            event = Event(
                title=title,
                location=location,
                date=date.today() + timedelta(days=days),
                description=description,
                max_capacity=capacity,
            )
            db.add(event)
            await db.flush()
            db.add_all(
                [
                    Registration(
                        event_id=event.id,
                        employee_name=f"Demo attendee {i}",
                        employee_email=f"guest{i}@example.com",
                    )
                    for i in range(1, bookings + 1)
                ]
            )
    print("Added six sample events with fictional attendees.")


async def main() -> None:
    """Close the CLI's database connection pool before exiting."""
    try:
        await seed()
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
