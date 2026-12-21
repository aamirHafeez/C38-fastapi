"""Pydantic contracts for API input, output and error documentation."""

from datetime import date as CalendarDate
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class Token(BaseModel):
    """An OAuth2 password-flow response with a short-lived JWT."""

    access_token: str = Field(examples=["eyJ..."])
    token_type: Literal["bearer"] = "bearer"


class Error(BaseModel):
    """A human-readable explanation of an application error."""

    detail: str = Field(examples=["Invalid credentials or expired token."])


class Input(BaseModel):
    """Trim whitespace and reject misspelled fields or PostgreSQL-incompatible text."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    @field_validator("*", mode="before")
    @classmethod
    def reject_null_bytes(cls, value: object) -> object:
        """PostgreSQL character columns cannot store a NUL character."""
        if isinstance(value, str) and "\x00" in value:
            raise ValueError("Text cannot contain a null byte")
        return value


class EventFields(Input):
    """Fields common to creating and replacing an event."""

    title: str = Field(min_length=1, max_length=150, examples=["Python workshop"])
    description: str = Field(
        min_length=1,
        max_length=3000,
        examples=["Build and test an async API with the platform team."],
    )
    date: CalendarDate = Field(
        examples=["2027-03-18"], description="Local date, YYYY-MM-DD"
    )
    location: str = Field(min_length=1, max_length=200, examples=["Studio 4"])
    max_capacity: int = Field(strict=True, gt=0, le=2_147_483_647, examples=[24])

    @field_validator("date", mode="before")
    @classmethod
    def calendar_date_only(cls, value: object) -> object:
        """Reject Unix timestamps and datetimes when a day is required."""
        if not isinstance(value, CalendarDate) and (
            not isinstance(value, str)
            or len(value) != 10
            or value[4] != "-"
            or value[7] != "-"
        ):
            raise ValueError("Use a date in YYYY-MM-DD format")
        return value


class EventCreate(EventFields):
    """A new event without server-managed fields."""


class EventUpdate(EventFields):
    """Full replacement of the editable fields with PUT."""


class EventRead(EventFields):
    """The saved event, including the ID used in follow-up requests."""

    model_config = ConfigDict(from_attributes=True)
    id: int = Field(examples=[1])

    registered_count: int = Field(ge=0, examples=[0])


class RegistrationCreate(Input):
    """Identify an employee by a case-insensitive work email."""

    employee_name: str = Field(min_length=1, max_length=120, examples=["Sam Lee"])
    employee_email: EmailStr = Field(max_length=254, examples=["sam@example.com"])

    @field_validator("employee_email")
    @classmethod
    def normalize_email(cls, email: str) -> str:
        """Treat differently cased versions of the same address as one employee."""
        return email.lower()


class RegistrationRead(RegistrationCreate):
    """The reservation ID is needed for cancellation."""

    model_config = ConfigDict(from_attributes=True)
    id: int = Field(examples=[1])
    event_id: int = Field(examples=[1])


class Page(Input):
    """Offset-based paging shared by both collections."""

    skip: int = Field(default=0, ge=0, le=2_147_483_647, description="Records to skip")
    limit: int = Field(default=10, ge=1, le=100, description="Maximum page size")


class EventQuery(Page):
    """Optional filters are applied together before pagination."""

    title: str | None = Field(
        None,
        min_length=1,
        max_length=150,
        description="Literal, case-insensitive substring",
        examples=["Python"],
    )
    date: CalendarDate | None = Field(
        None, description="Exact local date, YYYY-MM-DD", examples=["2027-03-18"]
    )

    @field_validator("date", mode="before")
    @classmethod
    def validate_day(cls, value: object) -> object:
        """Accept the same exact date format as event writes."""
        return None if value is None else EventFields.calendar_date_only(value)
