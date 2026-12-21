"""Pydantic contracts for API input, output and error documentation."""

from typing import Literal

from pydantic import BaseModel, Field


class Token(BaseModel):
    """An OAuth2 password-flow response with a short-lived JWT."""

    access_token: str = Field(examples=["eyJ..."])
    token_type: Literal["bearer"] = "bearer"


class Error(BaseModel):
    """A human-readable explanation of an application error."""

    detail: str = Field(examples=["Invalid credentials or expired token."])
