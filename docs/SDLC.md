# SDLC and Delivery

Solo, AI-assisted development. `master` is always deployable. Changes land on short-lived branches
and merge back, except documentation-only changes, which go directly to `master`.

## 1. Definition of done

A change is done when:

- [ ] The behavior is implemented in the correct module, not in a router or widget.
- [ ] Tests cover the happy path, the invariant, and the error path.
- [ ] `ruff check`, `ruff format --check`, `mypy`, and `pytest` pass.
- [ ] A migration exists and upgrades a fresh database (if the schema changed).
- [ ] OpenAPI is updated and the Dart client is regenerated and compiles (if the API changed).
- [ ] New user-facing strings are in ARB files, with the default locale updated.
- [ ] Money is `Decimal`/`NUMERIC` and dates respect the user timezone.
- [ ] No secrets, tokens, or raw financial payloads are logged.
- [ ] The relevant docs are updated, including `AGENTS.md` when the repo shape changes.

## 2. Testing strategy

**Unit:** money rounding, largest-remainder splits, sign conventions, FX conversion, RRULE
calculation, TWR, XIRR, rebalancing. These are pure functions and do not need a database.

**Integration:** real PostgreSQL through testcontainers. Cover auth isolation, ledger invariants,
idempotent retries, void/reversal, recurring uniqueness, settlement allocation, and portfolio cash
linkage. Alembic migrations run in the test setup rather than `create_all`.

**Property-based:** Hypothesis for "postings sum to zero", "split shares sum to total", and
"rounding never creates or destroys money".

**Contract:** OpenAPI schema snapshot and a generated Dart client compile step.

**Client:** widget tests in English and `zh-Hans`, formatting golden tests, form validation, and
offline outbox tests: queued create, retry, duplicate UUID, ordering, and refresh after replay.

**End to end:** Compose with seed data, then a scripted smoke flow: first-run setup, create ledger
and accounts, add an expense online and one offline, sync, split dinner, settle, add broker and
trade, view holdings and net worth.

**Test hygiene:** one Postgres container per session, transactional rollback or table truncation per
test, factory fixtures, no shared mutable state, no order dependence.

## 3. Git workflow

- `master` is the only long-lived branch and always deployable. Every change lands on a short-lived
  `feature/...` or `fix/...` branch and merges back; documentation-only changes may go directly to
  `master`.
- Merge with a merge commit and keep the branch's commits intact. Do not squash, so each commit
  group stays reviewable.
- Commit messages follow the conventional format and scopes in `AGENTS.md`; the `commit-msg` skill
  generates them.
- Backend first. When the API changes, regenerate the Dart client and commit it before the client
  change.
- One logical change per commit. Do not mix formatting, refactoring, and behavior.
- Do not push unless explicitly asked.

Before merging: the section 4 gates pass locally, the feature works end to end, ledger invariants
and tenant isolation have no regressions, the migration path is documented, and the client compiles
against the generated contract.

## 4. Quality gates

**Pre-commit:** `ruff check`, `ruff format --check`, `mypy` on changed Python files, trailing
whitespace, and a secret scan. The full test suite belongs in CI.

**CI (GitHub Actions):**

- Backend: `uv sync --frozen`, `ruff check`, `ruff format --check`, `mypy app`, `pytest`,
  `alembic upgrade head`, `alembic check`.
- Client: `flutter analyze`, `flutter test`, regenerate the API client, compile it.
- Docker: build the API image.
- Dependencies: `pip-audit` or `uv audit`.

**Manual review:** cross-ledger access is denied; money rounding and split remainders are correct;
dates are local dates and timestamps UTC; no user-facing string bypasses l10n; no secret in the
repo or Compose defaults.

## 5. Release

Use semantic versioning. A release is a tag on `master` plus a changelog entry.

Self-host upgrade:

1. Back up the database and volumes.
2. Pull the new image tag.
3. Run `alembic upgrade head`.
4. Start the API and worker.
5. Smoke test login, dashboard, and one transaction.

Rollback: restore the backup and run the previous image tag. The backup, not a downgrade migration,
is the rollback.
