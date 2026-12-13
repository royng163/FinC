# Contributing

FinC is a self-hosted personal finance app: expense tracking, group bill splitting, and portfolio
management on one double-entry ledger. Contributions are welcome.

## Before you start

- Read `docs/SYSTEM_DESIGN.md` for the architecture, accounting rules, and project structure.
- Read `docs/DATA_MODEL.md` before touching a table.
- Open an issue before a change that alters the data model, the API contract, or the auth flow.

## Local setup

Backend, from `backend/`:

```bash
cp .env.example .env
uv sync --extra dev
uv run pre-commit install
uv run uvicorn app.main:app --reload
```

Client, from `client/`:

```bash
flutter pub get
flutter run
```

Integration tests use a PostgreSQL testcontainer and skip when Docker is unavailable.

## Branches

Branch from `master` and keep the branch short-lived. Name it after the change:

```
<type>/<scope>-<short-description>
```

`type` and `scope` are the same values the commit message uses, for example `feat/ledger-transactions`,
`fix/auth-refresh`, or `docs/data-model`. Documentation-only changes may go directly to `master`.

## Commits

Conventional Commits: `type(scope): description`.

- Types: `feat`, `fix`, `refactor`, `perf`, `test`, `docs`, `build`, `ci`, `chore`.
- Scopes: `auth`, `ledger`, `splits`, `portfolio`, `marketdata`, `reporting`, `ui`, `client`,
  `deploy`, `docs`.
- One logical change per commit. Describe behavior, not the files touched.
- Keep commit groups intact inside a branch. Do not squash them.

## Definition of done

A change is done when:

- The behavior lives in the correct module, not in a router or a widget.
- Tests cover the happy path, the invariant, and the error path.
- `ruff check`, `ruff format --check`, `mypy`, and `pytest` pass.
- A migration upgrades a fresh database, if the schema changed.
- OpenAPI is regenerated and the Dart client compiles, if the API changed.
- New user-facing strings are in ARB files with the default locale updated.
- Money is `Decimal`/`NUMERIC` and dates respect the user timezone.
- No secrets, tokens, or raw financial payloads are logged.
- The affected docs are updated, including `AGENTS.md` when the repo shape changes.

## Testing

- **Unit:** money rounding, largest-remainder splits, sign conventions, FX conversion, RRULE
  calculation, TWR, XIRR, and rebalancing. Pure functions, no database.
- **Integration:** real PostgreSQL through testcontainers. Cover auth isolation, ledger invariants,
  idempotent retries, void and reversal, recurring uniqueness, settlement allocation, and portfolio
  cash linkage. Migrations run in the test setup instead of `create_all`.
- **Property-based:** Hypothesis for "postings sum to zero", "split shares sum to total", and
  "rounding never creates or destroys money".
- **Contract:** OpenAPI snapshot plus a generated Dart client compile step.
- **Client:** widget tests in English and `zh-Hans`, formatting goldens, form validation, and
  offline outbox tests for queued create, retry, duplicate UUID, ordering, and refresh after replay.
- **End to end:** Compose with seed data, then first-run setup, an online and an offline expense,
  sync, a split and settlement, a broker trade, and the net worth view.
- **Hygiene:** one Postgres container per session, rollback or truncation per test, factory
  fixtures, no shared mutable state, no order dependence.

## Checks

Backend:

```bash
uv run ruff check . && uv run ruff format --check .
uv run mypy app tests
uv run pytest
```

Client:

```bash
flutter analyze
flutter test
```

Run these before opening a pull request. CI runs the same commands plus the migration and Docker
build.

## Pull requests

Fork the repository, push the branch to your fork, and open a pull request against `master`. A pull
request is ready when the checks pass, the change is tested, and the affected docs are updated. The
maintainer merges with a merge commit.

## Docs

Docs describe the finished product in the present tense. State the decision and the rule that
follows from it. Do not add dates, roadmap or stage wording, or rejected alternatives; git history
holds that context.

- Architecture, accounting rules, and structure: `docs/SYSTEM_DESIGN.md`
- Column-level schema: `docs/DATA_MODEL.md`
- Scope: `docs/FEATURES.md`
- API rules: `docs/API_STANDARD.md`
- Production deployment: `docs/SELF_HOSTING.md`
