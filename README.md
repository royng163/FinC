# FinC

Self-hosted personal finance app: expense tracking with group bill splitting, plus portfolio
management across brokers. One double-entry ledger keeps expenses, receivables, cash, and
investments consistent.

## Status

Early foundation. What exists today:

- FastAPI backend with first-run admin setup, login, refresh token rotation, logout, and Argon2 hashing
- PostgreSQL `users` and `refresh_sessions` tables with Alembic migrations
- Auth and security tests; integration tests use a real PostgreSQL container
- CI for lint, types, tests, migrations, and the Docker build

Not built yet: ledger core, splits, portfolio, market data, reporting, background worker, Flutter
client. The earlier Flutter/Firebase app is preserved on `legacy/firebase-version` for UI reference;
it is not the current client.

## What it will do

- **Expense tracking**: accounts, hierarchical categories, income/expense/transfers, tags, budgets,
  recurring transactions, multi-currency.
- **Group splitting**: pay a group bill; only your share is an expense, the rest is a receivable.
  Settlements do not create income.
- **Portfolio**: multiple brokers, instruments, trades, holdings, cost basis, market prices,
  TWR/XIRR, rebalancing suggestions.
- **Self-hosted**: Docker Compose, PostgreSQL, no paid services required.

## Quick start

Requirements: Docker, Python 3.12+, [uv](https://docs.astral.sh/uv/).

```bash
# 1. Database (defaults match deploy/docker-compose.yml)
cd deploy
docker compose -f docker-compose.yml -f docker-compose.dev.yml up -d db

# 2. Backend
cd ../backend
uv sync --extra dev
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

API docs: <http://localhost:8000/docs>

First run: call `POST /api/v1/auth/setup` once to create the admin, or use the Swagger UI. After
that, registration is closed by default.

```bash
curl -X POST http://localhost:8000/api/v1/auth/setup \
  -H 'Content-Type: application/json' \
  -d '{"email":"you@example.com","password":"change-this-password","display_name":"You"}'
```

Tests: unit tests always run. Integration tests use testcontainers and are skipped when Docker is
not available.

```bash
cd backend
uv run pytest
```

## Repository layout

```
backend/   FastAPI app, Alembic migrations, tests
client/    Flutter app (not scaffolded yet)
deploy/    Docker Compose, Caddy, env example
docs/      System design, data model, features, delivery
```

## Docs

- [System design](docs/SYSTEM_DESIGN.md): architecture, structure, stack, accounting rules
- [Data model](docs/DATA_MODEL.md): column-level schema for every table
- [Features](docs/FEATURES.md): scope
- [API standard](docs/API_STANDARD.md): paths, payloads, pagination, errors
- [Self-hosting](docs/SELF_HOSTING.md): deployment, upgrades, backups
- [Contributing](CONTRIBUTING.md): setup, branches, commits, pull requests

## License

[MIT](LICENSE)
