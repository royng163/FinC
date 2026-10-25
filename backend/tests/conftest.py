from __future__ import annotations

import os
from collections.abc import AsyncGenerator
from pathlib import Path

import pytest
import pytest_asyncio
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession
from testcontainers.community.postgres import PostgresContainer

from alembic import command

_postgres: PostgresContainer | None = None
_db_error: Exception | None = None

_BACKEND_ROOT = Path(__file__).resolve().parent.parent


def pytest_configure(config: pytest.Config) -> None:
    global _postgres, _db_error
    try:
        _postgres = PostgresContainer("postgres:16-alpine")
        _postgres.start()
    except Exception as exc:  # Docker unavailable is a normal local case.
        _db_error = exc
        os.environ.setdefault(
            "DATABASE_URL",
            "postgresql+asyncpg://finc:finc@localhost:5432/finc",
        )
        os.environ.setdefault("ENV", "test")
        return

    sync_url = _postgres.get_connection_url()
    async_url = sync_url.replace("postgresql+psycopg2", "postgresql+asyncpg")
    os.environ["DATABASE_URL"] = async_url
    os.environ["ENV"] = "test"

    alembic_config = Config(str(_BACKEND_ROOT / "alembic.ini"))
    alembic_config.set_main_option("script_location", str(_BACKEND_ROOT / "alembic"))
    try:
        command.upgrade(alembic_config, "head")
    except Exception:
        _postgres.stop()
        _postgres = None
        raise


def pytest_unconfigure(config: pytest.Config) -> None:
    if _postgres is not None:
        _postgres.stop()


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if _db_error is None:
        return
    skip = pytest.mark.skip(reason=f"PostgreSQL testcontainer unavailable: {_db_error}")
    for item in items:
        if "integration" in item.keywords:
            item.add_marker(skip)


@pytest_asyncio.fixture(scope="session")
async def db_engine() -> AsyncGenerator[AsyncEngine, None]:
    if _db_error is not None:
        pytest.skip(f"PostgreSQL testcontainer unavailable: {_db_error}")
    from app.core.database import engine

    yield engine
    await engine.dispose()


@pytest_asyncio.fixture()
async def client(db_engine: AsyncEngine) -> AsyncGenerator[AsyncClient, None]:
    if _db_error is not None:
        pytest.skip(f"PostgreSQL testcontainer unavailable: {_db_error}")

    from app.core.database import async_session_factory, get_db
    from app.main import app

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with async_session_factory() as session:
            yield session

    app.dependency_overrides[get_db] = override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client

    app.dependency_overrides.clear()
    async with db_engine.begin() as connection:
        await connection.execute(text("TRUNCATE TABLE refresh_sessions, users CASCADE"))
