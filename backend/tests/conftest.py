from __future__ import annotations

import os
import subprocess
import sys
from collections.abc import AsyncGenerator, Iterator
from pathlib import Path

import pytest
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.pool import NullPool
from testcontainers.community.postgres import PostgresContainer

BACKEND = Path(__file__).resolve().parents[1]
TEST_SECRET = "test-secret-key-with-at-least-32-characters"


@pytest.fixture(scope="session")
def database_url() -> Iterator[str]:
    """Start PostgreSQL, apply migrations, and yield its async URL."""
    try:
        container = PostgresContainer("postgres:16-alpine")
        container.start()
    except Exception as exc:
        pytest.skip(f"integration tests need Docker: {exc}")

    try:
        url = container.get_connection_url().replace("postgresql+psycopg2", "postgresql+asyncpg")
        env = os.environ.copy()
        env.update({"DATABASE_URL": url, "ENV": "test", "JWT_SECRET_KEY": TEST_SECRET})
        subprocess.run(
            [sys.executable, "-m", "alembic", "upgrade", "head"],
            cwd=BACKEND,
            env=env,
            check=True,
            capture_output=True,
        )
        yield url
    finally:
        container.stop()


@pytest.fixture(scope="session")
def app(database_url: str) -> FastAPI:
    """Build the application with the database dependency pointed at the container."""
    from app.core.database import get_db
    from app.main import create_app

    engine: AsyncEngine = create_async_engine(database_url, poolclass=NullPool)
    session_factory = async_sessionmaker(engine, expire_on_commit=False)

    async def override_get_db() -> AsyncGenerator[AsyncSession, None]:
        async with session_factory() as session:
            yield session

    application: FastAPI = create_app()
    application.dependency_overrides[get_db] = override_get_db
    application.state.test_engine = engine
    return application


@pytest.fixture(autouse=True)
async def clean_database(request: pytest.FixtureRequest) -> AsyncGenerator[None, None]:
    """Empty user-owned financial tables after every integration test."""
    if request.node.get_closest_marker("integration") is None:
        yield
        return
    app = request.getfixturevalue("app")
    yield
    async with app.state.test_engine.begin() as connection:
        await connection.execute(text("TRUNCATE refresh_sessions, users CASCADE"))


@pytest.fixture
async def client(app: FastAPI) -> AsyncGenerator[AsyncClient, None]:
    """HTTP client that talks to the app in-process."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as http_client:
        yield http_client
