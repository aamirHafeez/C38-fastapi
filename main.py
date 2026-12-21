"""HTTP routes, OpenAPI metadata and application lifecycle."""

from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI
from fastapi.security import OAuth2PasswordRequestForm
from fastapi_offline import FastAPIOffline

import schemas
import services
from db import Database, create_tables, engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Create missing tables on startup and release the pool on shutdown."""
    try:
        await create_tables()
        yield
    finally:
        await engine.dispose()


app = FastAPIOffline(
    title="Acme Events API",
    version="1.0.0",
    description=(
        "Browse events and register using a work email. Organizers can sign in "
        "with **Authorize** to manage events, view rosters and cancel registrations."
    ),
    lifespan=lifespan,
    swagger_ui_parameters={
        "defaultModelsExpandDepth": -1,
        "persistAuthorization": False,
    },
)
protected = [Depends(services.require_organizer)]
auth_error = {
    401: {"model": schemas.Error, "description": "Missing or invalid credentials"}
}


@app.post(
    "/auth/token",
    tags=["Authentication"],
    responses=auth_error,
    summary="Sign in as an organizer",
)
async def sign_in(
    db: Database, form: Annotated[OAuth2PasswordRequestForm, Depends()]
) -> schemas.Token:
    """Exchange the username and password from create_user.py for a Bearer token."""
    return await services.login(db, form.username, form.password)
