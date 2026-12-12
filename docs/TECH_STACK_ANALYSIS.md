# Tech Stack Decisions

Decision record for a self-hosted personal finance app. Scope: solo build, mobile-first, Python for
portfolio math, API-first so web and desktop clients can follow. Each entry states the choice and the
rules that follow from it.

---

## 1. Backend: FastAPI + Python

**Choice:** FastAPI, Pydantic v2, SQLAlchemy 2.x async, Alembic, PostgreSQL.

**Rules:** `mypy --strict` and Pydantic models are used throughout. Business logic lives in services,
not routers. There is no repository layer.

---

## 2. Database: PostgreSQL

**Choice:** PostgreSQL 16+, `NUMERIC` for money, JSONB for templates, partial unique indexes, and
window functions for reports.

**Rules:** migrations are mandatory and tested against a real Postgres. Performance snapshots are
stored as plain rows.

---

## 3. Cache and queue: Redis + SAQ

**Choice:** Redis and SAQ for recurring transactions, price fetches, and performance snapshots. Redis
also serves quote caching and rate limits. Jobs are asyncio-native and share the app's async stack.
SAQ is actively maintained, needs one runtime dependency, and runs cron inside the worker.

**Rules:** Redis and SAQ run in a dedicated worker service. The API enqueues jobs and the worker
executes them. Cron lives in the worker, so there is no separate scheduler process.

---

## 4. Client: Flutter

**Choice:** Flutter with Riverpod, `go_router`, `dio`, and `intl`/`gen_l10n` on iOS, Android,
desktop, and web.

**Rules:** the API stays client-agnostic. Flutter web serves the self-hosted dashboard.

### State and local data

**Choice:** Riverpod for state, Drift for the local store and an append-only outbox. Offline creates
are supported for new transactions and splits.

**Rules:** the server accepts client-generated UUIDs and returns the existing entity on a duplicate.
The client pushes the outbox before refreshing. Offline edits, voids, and settlements are not
supported.

---

## 5. Auth: PyJWT + pwdlib/Argon2 + opaque refresh sessions

**Choice:** PyJWT for access tokens, `pwdlib[argon2]` for hashing, opaque refresh tokens stored
hashed in `refresh_sessions`, rotated on use, with reuse detection. First run creates the admin and
registration closes by default.

**Rules:** access tokens are short-lived (15 minutes). An admin CLI manages users and resets
passwords. 2FA, OIDC, and API keys are available.

---

## 6. Accounting: double-entry ledger

**Choice:** signed postings, debit-positive, every transaction balances in base currency.
Foreign-currency accounts hold balances in their own currency with `base_amount` at the transaction
rate; FX impact is a report memo. Metadata is edited in place; money changes are reversed; delete is
a void.

**Rules:** the sign convention is documented and tested. The frontend renders API results and never
computes balances.

---

## 7. Market data: provider interface + one free adapter

**Choice:** a `MarketDataProvider` protocol with `get_quote` and `get_historical`, one free adapter,
and manual price entry always available.

**Rules:** source and fetch time are stored with every price. Manual prices take precedence for that
date. Provider terms and rate limits are respected.

---

## 8. API contract: OpenAPI -> generated Dart client

**Choice:** FastAPI generates OpenAPI; `openapi-generator` with the `dart-dio` generator produces the
client. Regenerate after every contract change.

**Rules:** the generator version is pinned. CI regenerates and compiles the client. Money is a string
in JSON.

---

## 9. Infrastructure: Docker Compose + Caddy

**Choice:** Compose with `api`, `db`, and `proxy` (Caddy). Redis and the SAQ worker are separate
services. Caddy handles TLS.

**Rules:** healthchecks gate readiness, migrations run before the API starts, Postgres and Redis
ports are not published in production, and backup/restore is documented. Secrets come from the
environment, not the Compose file.

---

## 10. Tooling

**Choice:** `uv` with a committed lockfile, `ruff` for lint and format, `mypy --strict`, `pytest`

- `pytest-asyncio` + `testcontainers`, `pre-commit`, and GitHub Actions.

**Rules:** `uv.lock` is committed. CI runs lint, types, tests, migration checks, and the Docker
build. Dependency audits run with `pip-audit` or `uv audit`.

---

## Stack summary

| Component    | Choice                          |
| ------------ | ------------------------------- |
| Backend      | FastAPI + Python                |
| Database     | PostgreSQL                      |
| Queue        | Redis + SAQ                     |
| Client       | Flutter + Riverpod              |
| Offline      | Append-only creates             |
| Auth         | PyJWT + pwdlib + opaque refresh |
| Accounting   | Double-entry                    |
| Market data  | One free adapter + manual       |
| API contract | OpenAPI -> Dart                 |
| Infra        | Compose + Caddy                 |
| Tooling      | uv, ruff, mypy, pytest, CI      |
