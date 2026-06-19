# Tech Stack Decisions

Decision record for a self-hosted personal finance app. Scope: solo build, mobile-first, Python for
portfolio math, API-first so web/desktop clients can follow. Each entry records the choice, why,
rejected alternatives, and the consequence to live with.

Library status checked 2026-10-25.

---

## 1. Backend: FastAPI + Python

**Choice:** FastAPI, Pydantic v2, SQLAlchemy 2.x async, Alembic, PostgreSQL.

**Why:** the portfolio domain needs numeric tooling (`numpy`, `scipy`) for XIRR, TWR chaining, and
rebalancing. Python has that natively. Pydantic gives request validation and OpenAPI generation,
which feeds the Dart client. The app is I/O-bound, so async SQLAlchemy is a good fit.

**Rejected:**

- NestJS: the TypeScript sharing argument disappears because the client is Dart, and finance math is
  weaker in JS.
- Spring Boot: too heavy and verbose for a solo build.
- Go: excellent runtime, but the numeric and data tooling is thinner and the code volume is higher.

**Consequence:** use `mypy --strict` and Pydantic models; keep business logic in services, not
routers. Do not add a repository layer until a second storage implementation exists.

---

## 2. Database: PostgreSQL

**Choice:** PostgreSQL 16+, `NUMERIC` for money, JSONB for templates, partial unique indexes,
window functions for reports.

**Why:** ACID, correct decimal arithmetic, strong constraint support, and partial indexes for
snapshots and soft-delete rules. It is the default self-hosted database and has no licensing
surprise.

**Rejected:** MySQL (weaker partial-index and JSON ergonomics), MongoDB (no relational ledger
constraints).

**Not using TimescaleDB.** Performance snapshots are small for a personal app. Add a time-series
extension only if snapshot volume actually becomes a problem.

**Consequence:** migrations are mandatory, not optional. Test them against a real Postgres, not
SQLite.

---

## 3. Cache and queue: Redis + ARQ

**Choice:** Redis + ARQ for recurring transactions, price fetches, and performance snapshots.

**Why:** ARQ is asyncio-native, simple, and Redis is already useful for quote caching and rate
limits. It is maintained (0.28.0, April 2026).

**Rejected:** Celery/RabbitMQ (more moving parts), `cron` (no app context), in-process scheduler
(duplicate jobs when the API runs multiple workers; needs an advisory lock to be safe).

**Consequence:** Redis and ARQ are not installed in P0. Stage 5 adds Redis, ARQ, and the worker
service together. Do not ship a worker service before the worker code exists; the previous Compose
file started one that imported a missing module. If the goal shifts to the simplest possible
self-host, replace ARQ with APScheduler plus a Postgres advisory lock and drop Redis. That trade is
acceptable; pick one and remove the other.

---

## 4. Client: Flutter

**Choice:** Flutter + Riverpod + `go_router` + `dio` + `intl`/`gen_l10n`. Native iOS/Android now,
desktop later. Web is optional.

**Why:** one codebase for mobile and desktop, full UI control, strong tooling, and a mature
localization stack. The backend is API-first, so a separate web client remains possible.

**Rejected:** React Native (weaker desktop story), separate mobile and web codebases (double the
work for a solo project).

**Consequence:** Flutter web is fine for a self-hosted dashboard, not for public SEO or
accessibility-critical pages. Do not force web into the MVP. If web becomes first-class, build a
separate client against the same OpenAPI contract.

### State and local data

**Choice:** Riverpod for state. Drift for a local store and an append-only outbox. Offline creates
are supported for new transactions and splits; offline edits, voids, and settlements are not.

**Why:** append-only creates need client-generated ids, an ordered outbox, idempotent POSTs, and a
refresh on reconnect. That is tractable. Offline updates need conflict resolution, tombstones, and a
delta protocol, which is a second project.

**Rejected:** full offline CRUD (sync and conflict complexity before the ledger is stable), read-only
cache only (does not meet the offline-create requirement), Hive (no SQL), Isar (less mature).

**Consequence:** the server must accept client UUIDs and return the existing entity on a duplicate.
The client pushes the outbox before refreshing. Do not add offline edits without a real sync design.

---

## 5. Auth: PyJWT + pwdlib/Argon2 + opaque refresh sessions

**Choice:** PyJWT for access tokens, `pwdlib[argon2]` for hashing, opaque refresh tokens stored
hashed in `refresh_sessions`, rotated on use, with reuse detection. Single-user self-host: first run
creates the admin, then registration closes by default.

**Why:**

- `python-jose` 3.5.0 (latest, May 2025) is affected by CVE-2026-85394, a critical algorithm
  confusion issue. The app restricts decoding to HS256, which reduces exposure, but there is no
  fixed release. PyJWT 2.15.x is maintained.
- `passlib` last released in 2020 and warns on modern Python. `pwdlib` 0.3.x is maintained and is
  what FastAPI's own docs now recommend.
- Stateless refresh JWTs cannot be revoked. Opaque refresh tokens make logout, "log out everywhere",
  and reuse detection possible.
- A self-hosted personal instance does not need public signup, email verification, or an email
  provider in v1. The multi-user schema stays for a household instance later.

**Rejected:** Keycloak (overkill for self-host), stateless refresh JWTs (no revocation), passlib,
python-jose, open registration on a self-hosted instance.

**Consequence:** add a `refresh_sessions` table and a `/me` endpoint. Access tokens stay short-lived
(15 minutes). First-run setup and an admin CLI matter more than a public registration flow. 2FA and
OIDC are Phase 2.

---

## 6. Accounting: double-entry ledger

**Choice:** signed postings, debit-positive, every transaction balances in base currency.
Foreign-currency accounts hold balances in their own currency with `base_amount` at the transaction
rate; v1 has no revaluation or FX P&L postings. Metadata can be edited; money changes are reversed;
delete is a void.

**Why:** transfers, splits, receivables, and foreign currency become mechanical instead of special
cases. The ledger is auditable and reports are derivable.

**Rejected:** single-entry with an `effectiveAmount` field (splits and FX need special cases; no
audit trail).

**Consequence:** the sign convention must be documented and tested. Read `SYSTEM_DESIGN.md` section 3
before writing any ledger code. The frontend never computes balances; it renders API results.

---

## 7. Market data: provider interface + one free adapter

**Choice:** a `MarketDataProvider` protocol with `get_quote` and `get_historical`; one free adapter in
MVP (Yahoo or Finnhub); manual price entry always available.

**Why:** avoids vendor lock-in and keeps the app usable when a free tier rate-limits or disappears.
Manual prices cover untracked instruments at no cost.

**Rejected:** paid-only provider (unnecessary for personal use), manual-only (poor valuation UX),
three adapters in MVP (maintenance before the domain works).

**Consequence:** store source and fetch time with every price. Manual prices take precedence for
that date. Respect provider terms; do not redistribute data.

---

## 8. API contract: OpenAPI -> generated Dart client

**Choice:** FastAPI generates OpenAPI; `openapi-generator` with the `dart-dio` generator produces the
client. Regenerate after every contract change.

**Why:** one source of truth for request and response types; the client cannot silently drift.

**Rejected:** hand-written Dart models (drift and duplication), GraphQL (more moving pieces for a
small REST API).

**Consequence:** pin the generator version. Add a CI step that regenerates and compiles the client.
Money is a string in JSON; do not let the generator turn it into a `double`.

---

## 9. Infrastructure: Docker Compose + Caddy

**Choice:** Compose with `api`, `worker`, `db`, `redis`, and `proxy` (Caddy). Dev and prod variants.
Caddy handles TLS.

**Why:** one-command self-host, automatic certificates, no Kubernetes.

**Rejected:** Kubernetes (overkill), Keycloak (overkill), MinIO (only when attachments arrive),
RabbitMQ (Redis is enough).

**Consequence:** add healthchecks, run migrations before the API starts, do not publish Postgres and
Redis ports in production, and document backup/restore. The current Compose file hardcodes secrets
and starts a worker with no code; fix both before calling it deployable.

---

## 10. Tooling

**Choice:** `uv` with a committed lockfile, `ruff` for lint and format, `mypy --strict`,
`pytest` + `pytest-asyncio` + `testcontainers`, `pre-commit`, GitHub Actions.

**Why:** reproducible installs, fast feedback, real PostgreSQL in tests, and CI that matches local
commands.

**Rejected:** unpinned `pip install` (drifts), mocks for the database (misses constraint and type
bugs), no CI (the docs already claim it; the repo has none).

**Consequence:** commit `uv.lock`; add `alembic check` to CI; run `pip-audit`/`uv audit` because auth
dependencies have had CVEs.

---

## P0 status

Applied:

- `python-jose` -> PyJWT; `passlib` -> `pwdlib[argon2]`.
- First-run admin setup, login, refresh rotation, reuse detection, logout, `/me`, and a registration
  switch that defaults to closed.
- Configured CORS origins; no wildcard with credentials.
- Docker image includes Alembic; Compose runs a migration service before the API.
- CI for lint, types, tests, migrations, and the Docker build.
- `LICENSE`, root `.gitignore`, and a client placeholder README/gitignore.

Still open:

- `uv.lock` is generated and CI uses `uv sync --frozen`; keep it current.
- The Flutter client is not scaffolded.
- The worker and Redis services are added in Stage 5.
- Postings still need `currency`, `base_amount`, and `fx_rate` when the ledger module lands.
- Transactions still need client-generated UUIDs and idempotent replay when the ledger module lands.
- Portfolio still needs a complete trade log when that module lands.
- `python-dateutil` for RRULE and `babel` for currency minor units are added with their modules, not
  before.
- The TimescaleDB claim is removed from the docs.

## Stack summary

| Component | Choice | Runner-up | Why |
|-----------|--------|-----------|-----|
| Backend | FastAPI + Python | NestJS | Finance math ecosystem |
| Database | PostgreSQL | MySQL | ACID, NUMERIC, partial indexes |
| Queue | Redis + ARQ (conditional) | APScheduler | Async jobs, one extra service |
| Client | Flutter + Riverpod | React Native | Mobile + desktop from one codebase |
| Offline | Append-only creates | Full offline CRUD | No conflict resolution |
| Auth | PyJWT + pwdlib + opaque refresh | Keycloak | Maintained, sufficient, revocable |
| Accounting | Double-entry | Single-entry | Correct by construction |
| Market data | One free adapter + manual | Paid feed | No cost, no lock-in |
| API contract | OpenAPI -> Dart | Hand-written client | One source of truth |
| Infra | Compose + Caddy | Kubernetes | Self-host simplicity |
| Tooling | uv, ruff, mypy, pytest, CI | pip, no CI | Reproducible and checked |
