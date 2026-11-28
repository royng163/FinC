# Backend (FastAPI)

Repo-wide rules live in the root `AGENTS.md`; this file covers `backend/` only.

## Layout

- `app/main.py`: app factory, CORS, `/health` and `/ready`.
- `app/core/`: config, database session, security, error handling.
- `app/auth/`: models, schemas, service, router for first-run setup and refresh sessions.
- `alembic/`: migrations. `tests/`: pytest suite with Docker-backed integration tests.
- `pyproject.toml` and `uv.lock`: dependency set; keep `uv.lock` current with `uv lock`.

## Working here

Run commands from `backend/` (see the root `AGENTS.md` Commands section). Integration tests need a
real PostgreSQL via Docker. CI runs `ruff check`, `ruff format --check`, `mypy app`, and `pytest`.

Money is `Decimal` mapped to PostgreSQL `NUMERIC`, never float. Apply schema changes through Alembic
migrations; the test setup runs migrations rather than `create_all`.
