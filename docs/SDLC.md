# SDLC and Delivery

Solo, AI-assisted development. Trunk-based: `master` is always deployable, feature branches are
short-lived, and one logical change goes into each commit.

The order below follows Track A (expense tracking + splits). Track B (portfolio first) swaps the
splits and portfolio stages. Do not build UI before the ledger contract is stable.

---

## 1. Milestones

### Stage 0: Foundation (partial)

Repo, Compose, FastAPI skeleton, PostgreSQL, Alembic, auth, tests, CI, health endpoint, first-run
admin setup.

**Exit criteria:** `pytest` passes against a real Postgres, CI is green, first-run setup and login
work, registration is closed after the admin exists, and `docker compose up` does not start a service
with no code.

### Stage 1: Ledger core

Accounts, categories, transactions, postings, zero-sum invariant, balances, net worth, transfers,
tags, ledger switcher, void/reversal, and a JSON export endpoint. Postings store `currency`,
`base_amount`, and `fx_rate` from day one even though the multi-currency UI comes later.

**Exit criteria:** every balance is derived from postings; invariant tests cover base-currency
balancing and rounding; cross-ledger access is denied by tests; a ledger can be exported and re-read.

### Stage 2: Client foundation

Flutter scaffold, bundle id, Riverpod, `go_router`, `dio`, Drift local store and append-only outbox,
generated Dart client, secure storage, first-run server URL, l10n, theme tokens, auth screens,
ledger switcher.

**Exit criteria:** login and session restore work against the real API; the English UI renders with
no hardcoded strings and the locale plumbing is tested; an offline-created transaction replays
without creating a duplicate.

### Stage 3: Expense UX

Transaction list and filters, detail, add/edit with locale-aware amount input, category and tag
management, dashboard basics.

**Exit criteria:** a full expense/income/transfer flow works on device; reports match ledger totals.

### Stage 4: Splits

Contacts, split groups, split entry, receivables, partial settlement, write-off, receivables
dashboard.

**Exit criteria:** the $300 dinner case produces $100 expense and $200 receivable; a repayment
reduces the receivable and creates no income; split shares sum exactly.

### Stage 5: Recurring and budgets

RRULE worker, idempotent materialization, catch-up policy, budget CRUD, spent-vs-limit, in-app
alerts.

**Exit criteria:** worker retries do not duplicate transactions; budgets include child categories;
missed runs are handled predictably.

### Stage 6: Multi-currency

FX rates, manual override, nearest-prior lookup, foreign-currency accounts, `base_amount` on every
posting, and base-currency reporting. No revaluation or realized/unrealized FX postings in v1; FX
impact is a memo.

**Exit criteria:** historical reports do not change when rates are updated; cross-currency
transactions balance in base value; foreign balances are valued for net worth without posting
revaluation entries; rounding is tested.

### Stage 7: Portfolio core

Brokers, instruments, aliases, trades, holdings across brokers, average cost, manual prices, ledger
cash linkage.

**Exit criteria:** holdings and cost basis match a known trade sequence; broker cash reconciles with
the ledger; net worth does not double-count cash.

### Stage 8: Market data and performance

One provider adapter, daily price job, snapshots, TWR, XIRR.

**Exit criteria:** TWR matches a hand-computed scenario; XIRR matches known-answer cashflows; missing
prices mark snapshots incomplete instead of producing a silent wrong return.

### Stage 9: Rebalancing and reporting

Target allocations, drift, suggested trades, dashboard and report endpoints, charts.

**Exit criteria:** suggestions reach target weights within tolerance and respect cash and minimum
trade constraints.

### Stage 10: Hardening

Import, backups and restore drill, rate limits, observability, seed data, e2e smoke, docs.

**Exit criteria:** a fresh self-host can be backed up and restored; a full export round-trips; CI
covers lint, types, tests, migrations, and client compilation.

---

## 2. Definition of done

A change is done when:

- [ ] The behavior is implemented in the correct module, not in a router or widget.
- [ ] Tests cover the happy path, the invariant, and the error path.
- [ ] `ruff check`, `ruff format --check`, `mypy`, and `pytest` pass.
- [ ] A migration exists and upgrades a fresh database (if the schema changed).
- [ ] OpenAPI is updated and the Dart client is regenerated and compiles (if the API changed).
- [ ] New user-facing strings are in ARB files, with the default locale updated; `zh-Hans` follows
      when that locale lands.
- [ ] Money is `Decimal`/`NUMERIC` and dates respect the user timezone.
- [ ] No secrets, tokens, or raw financial payloads in logs.
- [ ] The relevant docs are updated, including the current-state section in `AGENTS.md` if the repo
      shape changed.

---

## 3. Testing strategy

**Unit:** money rounding, largest-remainder splits, sign conventions, FX conversion, RRULE
calculation, TWR, XIRR, rebalancing. These are pure functions and should not need a database.

**Integration:** real PostgreSQL through testcontainers. Cover auth isolation, ledger invariants,
idempotent retries, void/reversal, recurring uniqueness, settlement allocation, and portfolio cash
linkage. Run Alembic migrations in the test setup, not `create_all`, so migrations are tested.

**Property-based:** Hypothesis for "postings sum to zero", "split shares sum to total", and
"rounding never creates or destroys money".

**Contract:** OpenAPI schema snapshot and a generated Dart client compile step.

**Client:** widget tests in English now and `zh-Hans` when it lands, formatting golden tests, form
validation, and offline outbox tests: queued create, retry, duplicate UUID, ordering, and refresh
after replay.

**End to end:** Compose with seed data, then a scripted smoke flow: first-run setup, create ledger
and accounts, add an expense online and one offline, sync, split dinner, settle, add broker and
trade, view holdings and net worth.

**Test hygiene:** one Postgres container per session, transactional rollback or table truncation per
test, factory fixtures, no shared mutable state, no order dependence.

---

## 4. Git workflow

- `master` is the only long-lived branch. Never commit directly to it.
- Feature branches: `feature/short-description`, `fix/short-description`.
- Conventional commits: `feat(scope): ...`, `fix(scope): ...`, `refactor(scope): ...`,
  `test(scope): ...`, `docs(scope): ...`, `chore(scope): ...`.
- Scopes: `auth`, `ledger`, `splits`, `portfolio`, `marketdata`, `reporting`, `ui`, `client`,
  `deploy`, `docs`.
- Backend first. If the API changed, regenerate the Dart client and commit it before the client
  change.
- One logical change per commit. Do not mix formatting, refactoring, and behavior in one commit.
- Do not run `git push` unless explicitly asked.

Before merging:

- [ ] CI passes.
- [ ] The feature works end to end.
- [ ] No regression in ledger invariants or tenant isolation.
- [ ] The migration is reversible, or the rollback path is documented.
- [ ] The client still compiles against the generated contract.

---

## 5. Quality gates

**Pre-commit:** `ruff check`, `ruff format --check`, `mypy` on changed Python files, trailing
whitespace, and a secret scan. Keep it fast; the full test suite belongs in CI.

**CI (GitHub Actions):**

- Backend: `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy app`, `pytest`,
  `alembic upgrade head`, `alembic check`.
- Client: `flutter analyze`, `flutter test`, regenerate the API client, compile it.
- Docker: build the API image.
- Dependencies: `pip-audit` or `uv audit`.

**Manual review:**

- Cross-ledger access is denied.
- Money rounding and split remainders are correct.
- Dates are local dates, timestamps are UTC.
- No user-facing string bypasses l10n.
- No secret in the repo or in Compose defaults.

---

## 6. Release

Use semantic versioning. A release is a tag on `master` plus a changelog entry. There are no
production users yet; keep the process light.

Self-host upgrade:

1. Back up the database and volumes.
2. Pull the new image tag.
3. Run `alembic upgrade head`.
4. Start the API and worker.
5. Smoke test login, dashboard, and one transaction.

Rollback: restore the backup and run the previous image tag. Do not rely on a downgrade migration
being perfect; the backup is the rollback.

---

## 7. Remaining gaps after P0

The backend foundation now has first-run setup, refresh sessions, `/me`, logout, CI, migrations, and
a working Compose path. What is still missing:

- `backend/uv.lock` exists; keep it current with `uv lock` when dependencies change.
- The Flutter client is not scaffolded; `client/` contains only a placeholder README and gitignore.
- The worker and Redis services are intentionally absent until Stage 5. Do not add a worker service
  before the worker code exists.
- No pre-commit config, seed data, backup script, or restore drill yet.
- Integration tests require Docker; they are skipped on a machine without it. CI runs them.
- Multi-currency, ledger, splits, and portfolio modules do not exist yet.
