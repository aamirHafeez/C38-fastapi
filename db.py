"""PostgreSQL configuration and the lifetime of one asynchronous session."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends
from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine
from sqlalchemy.orm import DeclarativeBase


class Settings(BaseSettings):
    """Load secrets from the environment, with a local .env for development."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: SecretStr
    jwt_secret: SecretStr = Field(min_length=32)
    access_token_minutes: int = Field(default=30, ge=1, le=1440)

    @field_validator("database_url")
    @classmethod
    def check_driver(cls, value: SecretStr) -> SecretStr:
        """Fail early if configured with a synchronous driver."""
        if not value.get_secret_value().startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use postgresql+asyncpg://")
        return value


class Base(DeclarativeBase):
    """Shared SQLAlchemy metadata for the application tables."""


settings = Settings()
engine = create_async_engine(
    settings.database_url.get_secret_value(), pool_pre_ping=True
)
SessionFactory = async_sessionmaker(engine, expire_on_commit=False)


async def get_db() -> AsyncIterator[AsyncSession]:
    """Close the session and roll back any unfinished work after each request."""
    async with SessionFactory() as session:
        yield session


Database = Annotated[AsyncSession, Depends(get_db)]


async def create_tables() -> None:
    """Create missing tables on a new installation without dropping existing data."""
    import models  # noqa: F401 - register all mapped classes before create_all

    async with engine.begin() as connection:
        await connection.run_sync(Base.metadata.create_all)
