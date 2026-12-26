# Backend (FastAPI)

Repo-wide rules live in the root `AGENTS.md`; this file covers `backend/` only.

## Layout

- `app/` follows bounded contexts; each context uses aggregate packages with router, schemas,
  service, and models separated by responsibility.
- `app/ledger/` contains the accounting domain: books and members, private accounts, book
  categories, currencies, transactions and postings, tags, balances, FX rates, account billing,
  credit cards, and rebate rules.
- `alembic/versions/` holds schema migrations. Run migrations instead of `create_all`.
- `tests/` contains unit tests and integration tests marked `integration`; integration tests use
  PostgreSQL through testcontainers and skip when Docker is unavailable.

## Working here

Run commands from `backend/` (see the root `AGENTS.md` Commands section). Run `ruff check`,
`ruff format --check`, `mypy app tests`, and `pytest` locally before merging.

Money is `Decimal` mapped to PostgreSQL `NUMERIC(38,18)`, never float. Use `localcontext` with
raised precision for multiplication and quantization, and quantize with the currency or asset
decimals from `currencies`. Response money fields use `MoneyString` so JSON output stays a fixed
decimal string.

SQLAlchemy models carry schema only; use `mapped_column(..., doc=...)` for non-obvious field
semantics. Private account ownership and `book_members` roles are enforced on every query;
shared-book responses hide other members' private account identifiers.
