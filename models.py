"""Database tables and the constraints that apply to every writer."""

from sqlalchemy import String
from sqlalchemy.orm import Mapped, mapped_column

from db import Base


class Organizer(Base):
    """An account provisioned out of band to manage events and attendee lists."""

    __tablename__ = "organizers"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
