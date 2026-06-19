# Backend (FastAPI)

Repo-wide rules live in the root `AGENTS.md`; this file covers `backend/` only.

## Layout

- `app/main.py`: app factory, CORS, `/health`.
- `pyproject.toml`: dependency set.

Auth, core helpers, migrations, and tests are absent on `master`; only `main.py` exists under
`app/`.

## Working here

Run commands from `backend/` (see the root `AGENTS.md` Commands section). No CI is configured, so
run `ruff check`, `ruff format --check`, `mypy app`, and `pytest` locally before merging.

Money is `Decimal` mapped to PostgreSQL `NUMERIC`, never float. Schema changes are Alembic
migrations, not `create_all`.
