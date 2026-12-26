# FinC Project Rules

Canonical instructions for code agents. Coding agents load this file directly from the repo root, so
keep it authoritative.

## What this is

Self-hosted personal finance app: expense tracking (qianjiapp-style) with group bill splitting, plus
portfolio management across multiple broker accounts. FastAPI + PostgreSQL + Flutter, with a
double-entry ledger as the accounting core.

## Repository layout

Directory-level `AGENTS.md` files carry area-specific conventions and load when work moves into that
tree. Repo-wide rules in this file always apply.

- `client/`: Flutter frontend. See `client/AGENTS.md`.
- `backend/`: FastAPI app, Alembic migrations, and tests. See `backend/AGENTS.md`.
- `deploy/`: Compose and Caddy. See `deploy/AGENTS.md`.

## Read first

- `docs/SYSTEM_DESIGN.md`: architecture, structure, stack, accounting rules
- `docs/DATA_MODEL.md`: column-level schema for every table
- `docs/FEATURES.md`: product scope
- `docs/API_STANDARD.md`: paths, payloads, pagination, errors
- `docs/SELF_HOSTING.md`: deployment, upgrades, backups
- `CONTRIBUTING.md`: setup, branches, commits, pull requests

## Commands

Backend, from `backend/`:

```bash
uv sync --extra dev
uv run ruff check . && uv run ruff format --check .
uv run mypy app tests
uv run pytest
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

`uv run pytest` skips integration tests when Docker is unavailable.

Client, from `client/`: `flutter analyze`, `flutter test`, `dart run build_runner build`.

## Invariants (never violate)

1. **Double-entry**: every transaction's postings balance in the book base currency
   (`sum(base_amount) = 0`). Money is `Decimal` and PostgreSQL `NUMERIC(38,18)`, never float.
   Every posting stores its currency, `base_amount`, and the FX rate used. Per-currency decimals
   come from `currencies`.
2. **Scope and privacy**: private balance accounts and portfolio data belong to one user. Books own
   transactions, categories, tags, budgets, reports, and membership through `book_members`. Shared
   book members see book transactions while other members' private accounts stay hidden; only the
   creator may edit, void, reverse, or refund a transaction.
3. **Portfolio spans brokers**: holdings and allocation queries aggregate across all broker accounts
   in the user's private asset pool.
4. **Postings are immutable**: description, payee, note, and tags may be edited in place. Changing an
   amount, account, or date creates a reversal plus a replacement. Delete is a void. Do not expose a
   hard-delete endpoint for financial rows.
5. **One source of truth per number**: account balances come from postings, receivable balances from
   receivable accounts, and portfolio value from positions and prices. Do not store a second cached
   copy without a rebuild path.
6. **No FX accounting**: foreign-currency and crypto accounts hold balances in their own currency
   and `base_amount` at the transaction rate. Do not post revaluation or realized/unrealized FX
   entries; show FX impact as a report memo. Manual FX rates and global rate history live in
   `fx_rates`; exact transaction rates live on postings.
7. **Offline is append-only**: the client may queue new transactions and splits. Offline edits, voids,
   settlements, and conflict resolution are out of scope. Server-side duplicate UUIDs are idempotent.

## Module map

```
backend/app/core/         config, security, database session, dependencies
backend/app/auth/         users, registration, login, refresh sessions
backend/app/ledger/       books, accounts, categories, currencies, transactions, postings, tags,
                          balances, FX, account billing, credit cards, rebate rules
backend/app/splits/       contacts, split groups, split details, settlements
backend/app/portfolio/    brokers, instruments, trades, holdings, performance, rebalancing
backend/app/marketdata/   provider interface, adapters, price cache
backend/app/reporting/    aggregate report endpoints
backend/app/worker/       scheduled jobs (recurring, prices, snapshots)
```

## API conventions

Paths, payloads, pagination, and errors follow `docs/API_STANDARD.md`.

- Base path `/api/v1`, Bearer access token.
- Book-scoped resources use `/api/v1/books/{book_id}/...`; private user resources use
  `/api/v1/accounts`, `/api/v1/credit-cards`, and `/api/v1/fx-rates`.
- Money and quantities are fixed-decimal JSON strings, never JSON floats. Include a separate
  currency or crypto asset code.
- Errors carry a stable machine code plus an English fallback, so clients can localize without
  parsing messages.
- Transaction lists use cursor pagination (`limit`, `cursor`, `next_cursor`). Small config lists may
  use `limit` and `offset`.
- Regenerate the Dart client after every OpenAPI change; never hand-edit generated code.

## Code comments

- Every function starts with a one-line docstring; use a longer one when the contract needs it.
- Inline comments explain non-obvious rules only, at most two lines. Do not narrate edits or history.

## Documentation

Docs describe the finished product in the present tense. State the decision and the rule that
follows. No dates, no stage or roadmap wording, no rejected alternatives; git history holds that
context. Column-level schema lives in `DATA_MODEL.md`, not in the design doc.

## Git

- `master` is the only long-lived branch and always deployable. Every change lands on a short-lived
  branch and merges back; documentation-only changes may go directly to `master`.
- Merge with a merge commit and keep the branch's commits intact; do not squash.
- Branch names, commit types, and scopes follow `CONTRIBUTING.md`.
- Backend first, then regenerate the client, then client changes.
