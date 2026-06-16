# FinC

Self-hosted personal finance app combining **expense tracking** (qianjiapp-style) with **portfolio management** across multiple broker accounts.

## Features

### Expense Tracking
- Double-entry ledger (GnuCash/Beancount approach)
- Hierarchical income/expense categories
- Transfers between accounts
- **Group bill splitting** -- pay for a group, only your share counts as expense
- Budgets per category/period
- Recurring transactions (iCalendar RRULE)
- Multi-currency with FX gain/loss tracking
- Tags, notes, bill images

### Portfolio Management
- Multiple broker accounts
- Investment tracking (stocks, ETFs, crypto, bonds, real estate, commodities)
- Holdings derived from trades (average cost / FIFO)
- **Time-weighted return (TWR)** -- how your investments performed
- **Money-weighted return (XIRR)** -- your actual return including timing
- **Rebalancing suggestions** -- target allocation vs current, suggested trades
- Pluggable market data (Yahoo, Finnhub, Alpha Vantage)

### Technical
- Self-hosted (Docker Compose)
- API-first (OpenAPI -> generated Dart client)
- Multi-user with JWT auth
- Offline support (Drift/SQLite)
- Mobile-first (Flutter: iOS/Android now, web/desktop later)

## Tech Stack

| Component | Technology |
|-----------|------------|
| Backend | FastAPI + Pydantic v2 + SQLAlchemy 2.0 |
| Database | PostgreSQL (NUMERIC for money, never float) |
| Cache/Queue | Redis + ARQ |
| Auth | JWT (access+refresh) + argon2 |
| Math | numpy / scipy (XIRR, TWR, rebalancing) |
| Frontend | Flutter + Riverpod + Drift |
| API Contract | OpenAPI -> generated Dart client |
| Infrastructure | Docker Compose (5 services) |

## Quick Start

```bash
# Clone
git clone <repo-url>
cd finC

# Start services
cd deploy
cp .env.example .env
docker compose up -d

# Backend
cd ../backend
pip install -e .[dev]
alembic upgrade head
uvicorn app.main:app --reload

# API docs
open http://localhost:8000/docs
```

## Project Structure

```
finC/
├── backend/              # FastAPI backend
│   ├── app/
│   │   ├── core/         # Config, security, DB
│   │   ├── auth/         # Authentication
│   │   ├── ledger/       # Double-entry accounting
│   │   ├── splits/       # Group bill splitting
│   │   ├── portfolio/    # Investment tracking
│   │   ├── marketdata/   # Price feeds
│   │   ├── reporting/    # Reports
│   │   └── worker/       # Background jobs
│   ├── alembic/          # Migrations
│   └── tests/
├── client/               # Flutter app
├── deploy/               # Docker Compose
└── docs/                 # Architecture, tech decisions
```

## Architecture

See [docs/SYSTEM_DESIGN.md](docs/SYSTEM_DESIGN.md) for full architecture.

Key principle: **double-entry ledger** where every transaction creates postings that sum to zero. This makes splits, transfers, and cross-currency transactions balance by construction.

## Development

See [docs/SDLC.md](docs/SDLC.md) for development process.

```bash
# Run tests
cd backend && pytest

# Lint
ruff check backend/
ruff format --check backend/

# Type check
mypy backend/app
```

## License

MIT
