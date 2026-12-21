"""HTTP routes, OpenAPI metadata and application lifecycle."""

from contextlib import asynccontextmanager
from pathlib import Path as FilePath
from typing import Annotated

from fastapi import Depends, FastAPI, Path, Query
from fastapi.responses import FileResponse
from fastapi.security import OAuth2PasswordRequestForm
from fastapi.staticfiles import StaticFiles
from fastapi_offline import FastAPIOffline

import models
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


EventId = Annotated[
    int, Path(ge=1, le=2_147_483_647, description="Event ID", examples=[1])
]
event_missing = {404: {"model": schemas.Error, "description": "Event not found"}}


@app.post(
    "/events",
    status_code=201,
    tags=["Events"],
    dependencies=protected,
    responses=auth_error,
    response_model=schemas.EventRead,
    summary="Create an event",
)
async def create_event(data: schemas.EventCreate, db: Database) -> models.Event:
    """Schedule an event with a title, description, date, location and seat limit."""
    return await services.create_event(db, data)


@app.get(
    "/events",
    tags=["Events"],
    response_model=list[schemas.EventRead],
    summary="Browse events",
)
async def list_events(
    db: Database, filters: Annotated[schemas.EventQuery, Query()]
) -> list[models.Event]:
    """Filter by partial title or exact date, then page through events in date and ID order."""
    return await services.list_events(db, filters)


@app.get(
    "/events/{event_id}",
    tags=["Events"],
    responses=event_missing,
    response_model=schemas.EventRead,
    summary="View an event",
)
async def get_event(event_id: EventId, db: Database) -> models.Event:
    """Get the details of one public event using its ID."""
    return await services.get_event(db, event_id)


@app.put(
    "/events/{event_id}",
    tags=["Events"],
    dependencies=protected,
    responses=auth_error
    | event_missing
    | {
        409: {"model": schemas.Error, "description": "Capacity below existing bookings"}
    },
    response_model=schemas.EventRead,
    summary="Update an event",
)
async def update_event(
    event_id: EventId, data: schemas.EventUpdate, db: Database
) -> models.Event:
    """Replace all editable fields without changing the event ID."""
    return await services.update_event(db, event_id, data)


@app.delete(
    "/events/{event_id}",
    tags=["Events"],
    status_code=204,
    dependencies=protected,
    responses=auth_error | event_missing,
    summary="Delete an event",
)
async def delete_event(event_id: EventId, db: Database) -> None:
    """Delete the event and all its registrations. A successful response has no body."""
    await services.delete_event(db, event_id)


@app.post(
    "/events/{event_id}/registrations",
    tags=["Registrations"],
    status_code=201,
    responses=event_missing
    | {
        409: {
            "model": schemas.Error,
            "description": "Duplicate email or event at capacity",
        }
    },
    response_model=schemas.RegistrationRead,
    summary="Register an employee",
)
async def register(
    event_id: EventId, data: schemas.RegistrationCreate, db: Database
) -> models.Registration:
    """Reserve one seat with a name and work email. Email matching ignores case."""
    return await services.register(db, event_id, data)


@app.get(
    "/events/{event_id}/registrations",
    tags=["Registrations"],
    dependencies=protected,
    responses=auth_error | event_missing,
    response_model=list[schemas.RegistrationRead],
    summary="View registrations",
)
async def list_registrations(
    event_id: EventId, db: Database, page: Annotated[schemas.Page, Query()]
) -> list[models.Registration]:
    """Organizers can view the roster in registration order."""
    return await services.list_registrations(db, event_id, page)


@app.delete(
    "/registrations/{registration_id}",
    tags=["Registrations"],
    dependencies=protected,
    status_code=204,
    responses=auth_error
    | {404: {"model": schemas.Error, "description": "Registration not found"}},
    summary="Cancel a registration",
)
async def cancel_registration(
    registration_id: Annotated[
        int, Path(ge=1, le=2_147_483_647, description="Registration ID", examples=[1])
    ],
    db: Database,
) -> None:
    """An organizer can release a seat using the registration ID from the roster."""
    await services.cancel_registration(db, registration_id)


assets = FilePath(__file__).parent / "static"
app.mount("/static", StaticFiles(directory=assets), name="static")


@app.get("/", include_in_schema=False)
async def event_board() -> FileResponse:
    """Serve the employee and organizer interface from the API origin."""
    return FileResponse(assets / "index.html")
