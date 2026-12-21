"""Exercise real PostgreSQL constraints in a fresh schema for every API test."""

from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine
from sqlalchemy.schema import CreateSchema, DropSchema

from db import Base, get_db, settings
from main import app
from models import Organizer
from security import issue_token, passwords


class TestSettings(BaseSettings):
    """Require an explicit dedicated test URL. Never fall back to the app database."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    test_database_url: SecretStr


@pytest.fixture(scope="session")
def password_hash():
    """Hash the test-only password once for the disposable organizer."""
    return passwords.hash("local-test-password")


@pytest.fixture
async def client(password_hash):
    """Override only the session provider, preserving real routes and authentication."""
    url = make_url(TestSettings().test_database_url.get_secret_value())
    if (
        url.drivername != "postgresql+asyncpg"
        or not (url.database or "").endswith("_test")
        or url.database == make_url(settings.database_url.get_secret_value()).database
    ):
        pytest.fail("Use a separate PostgreSQL TEST_DATABASE_URL ending in _test.")

    schema = "test_" + uuid4().hex
    # Qualify every table in both DDL and ORM queries. A connection proxy can
    # ignore the startup search_path and otherwise send writes to public.
    engine = create_async_engine(
        url, execution_options={"schema_translate_map": {None: schema}}
    )
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def test_session():
        """Create separate transactions, including for concurrent HTTP requests."""
        async with sessions() as db:
            yield db

    try:
        async with engine.begin() as connection:
            await connection.execute(CreateSchema(schema))
            # The schema was just created and cannot contain existing tables.
            await connection.run_sync(Base.metadata.create_all, checkfirst=False)
        async with sessions.begin() as db:
            db.add(Organizer(username="tester", password_hash=password_hash))

        app.dependency_overrides[get_db] = test_session
        async with AsyncClient(
            transport=ASGITransport(app=app), base_url="http://test"
        ) as http:
            yield http
    finally:
        app.dependency_overrides.pop(get_db, None)
        try:
            async with engine.begin() as connection:
                await connection.execute(
                    DropSchema(schema, cascade=True, if_exists=True)
                )
        finally:
            await engine.dispose()


@pytest.fixture
def auth():
    """Use the known first organizer in each new test schema."""
    return {"Authorization": f"Bearer {issue_token(1)}"}


@pytest.fixture
def event():
    """An editable payload with just two available seats."""
    return {
        "title": "Python workshop",
        "description": "Test a FastAPI service.",
        "date": "2027-03-18",
        "location": "Studio 4",
        "max_capacity": 2,
    }


@pytest.fixture
async def event_url(client, event, auth):
    """Create a real event for registration and update tests."""
    response = await client.post("/events", json=event, headers=auth)
    assert response.status_code == 201
    return f"/events/{response.json()['id']}"


@pytest.fixture
def employee():
    """A fictional employee with a valid address."""
    return {"employee_name": "Sam Lee", "employee_email": "sam@example.com"}
