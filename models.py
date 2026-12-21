"""Database tables and the constraints that apply to every writer."""

from datetime import date as CalendarDate

from sqlalchemy import (
    CheckConstraint,
    ForeignKey,
    String,
    Text,
    UniqueConstraint,
    func,
    select,
)
from sqlalchemy.orm import Mapped, mapped_column, column_property

from db import Base


class Organizer(Base):
    """An account provisioned out of band to manage events and attendee lists."""

    __tablename__ = "organizers"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))


class Registration(Base):
    """One normalized employee email may reserve one seat per event."""

    __tablename__ = "registrations"
    __table_args__ = (
        UniqueConstraint("event_id", "employee_email", name="one_seat_per_employee"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"))
    employee_name: Mapped[str] = mapped_column(String(120))
    employee_email: Mapped[str] = mapped_column(String(254))


class Event(Base):
    """An event is scheduled by local calendar date, with a positive seat limit."""

    __tablename__ = "events"
    __table_args__ = (CheckConstraint("max_capacity > 0", name="capacity_positive"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(150))
    description: Mapped[str] = mapped_column(Text)
    date: Mapped[CalendarDate] = mapped_column(index=True)
    location: Mapped[str] = mapped_column(String(200))
    max_capacity: Mapped[int]

    # Count seats in the event query, without loading personal details or a lazy relation.
    registered_count: Mapped[int] = column_property(
        select(func.count(Registration.id))
        .where(Registration.event_id == id)
        .correlate_except(Registration)
        .scalar_subquery()
    )
