# FinC System Design

Self-hosted personal finance app with two domains: expense tracking (accounts, categories,
income/expense/transfers, budgets, recurring transactions, multi-currency, group splits) and
portfolio management (multiple brokers, trades, holdings, cost basis, performance, rebalancing).

Goals: correct accounting, auditable data, self-hosting, API-first, more than one language.
Non-goals: bank/broker sync, tax filing, offline edits or voids, plugins. Decisions are in section 6.

---

## 1. Architecture

Modular monolith. Six bounded contexts live in one FastAPI deployable and are layered as
`router (HTTP) -> service (domain logic) -> SQLAlchemy models/session`. There is no repository
abstraction. This is the common layered structure for FastAPI services; FastAPI itself does not
prescribe a layout.

![FinC system architecture](diagrams/finc-architecture.png)

FastAPI owns all six contexts and is the only writer to PostgreSQL. Redis caches quotes, brokers SAQ
jobs, and holds rate-limit counters; the SAQ worker materializes recurring transactions, fetches
prices, and writes snapshots. Caddy terminates TLS.

### 1.1 Project structure

```
backend/app/
  main.py          app factory, router wiring, health endpoints
  core/            config, database session, security, error handling
  auth/            users, sessions, tokens
  ledger/          accounts, categories, transactions, postings, budgets, recurring rules, FX
  splits/          contacts, groups, allocations, settlements
  portfolio/       brokers, instruments, trades, holdings, performance, rebalancing
  marketdata/      provider interface, adapters, price cache
  reporting/       aggregate reports
  worker/          scheduled jobs
client/lib/
  app/             bootstrap, routing, theme
  core/            API client, local store, localization
  features/        auth, accounts, transactions, splits, portfolio, reports
deploy/            Compose, Caddy, environment example
```

Rules that keep files small:

- One package per bounded context. The context owns its router, schemas, service, and models.
- Inside a context, split by aggregate (`ledger/accounts/`, `ledger/transactions/`) once it holds
  more than a router and one service.
- Routers validate and delegate. Services own transactions, invariants, and cross-aggregate logic.
  Models carry schema only.
- A context calls another through its service, never by importing its models. A shared helper needs
  a second real caller before it leaves its package.
- A file past roughly 1000 lines is a review signal to split by responsibility, not a hard limit.

### 1.2 Stack

| Area           | Choice                                                 |
| -------------- | ------------------------------------------------------ |
| Backend        | FastAPI, Pydantic v2, SQLAlchemy 2.x async, Alembic    |
| Database       | PostgreSQL 16                                          |
| Queue          | Redis with SAQ, cron inside the worker                 |
| Client         | Flutter with Riverpod, go_router, dio, Drift           |
| Offline        | Append-only creates with client UUIDs                  |
| Auth           | PyJWT, pwdlib/Argon2, opaque rotating refresh sessions |
| Accounting     | Double-entry ledger with signed postings               |
| Market data    | Provider interface, one free adapter, manual prices    |
| API contract   | OpenAPI to a generated Dart client                     |
| Infrastructure | Docker Compose with Caddy                              |
| Tooling        | uv, ruff, mypy strict, pytest                          |

---

## 2. Tenancy and ledger scope

A user can own or access several ledgers (personal, business, household, shared).

- `ledger_access` holds one `owner` row per ledger plus one row per member with a role.
- Every financial row carries `ledger_id`; `user_id` means "created by", not the isolation boundary.
- Every request resolves the active ledger and verifies membership.
- Resources are nested under `/api/v1/ledgers/{ledger_id}`; the client sends the id explicitly,
  never a token claim that can go stale.

---

## 3. Accounting model

### 3.1 Sign convention

Postings store **debit-positive** signed amounts. Pick this once and never flip signs in the UI.

| Account type | Increase | Decrease | Normal balance |
| ------------ | -------- | -------- | -------------- |
| asset        | +        | -        | positive       |
| expense      | +        | -        | positive       |
| liability    | -        | +        | negative       |
| equity       | -        | +        | negative       |
| income       | -        | +        | negative       |

- Net worth = `sum(asset balances) + sum(liability balances)`; liabilities are already negative.
- Income reports = `-sum(income balances)`.
- A $10 expense is `Bank -10`, `Food +10`; a $1,000 salary is `Bank +1000`, `Salary -1000`; a $100
  transfer is `Bank -100`, `Cash +100` with no income or expense posting.

### 3.2 Money, currency, and rounding

- Amounts `NUMERIC(20,6)`, quantities `NUMERIC(28,10)`, FX rates `NUMERIC(20,10)`; `Decimal` in
  Python.
- API money is a JSON string with a separate currency code. JSON floats lose precision.
- Every posting stores `amount` in its currency, `base_amount` at the transaction date, and the
  `fx_rate` used; reports never re-convert with today's rate.
- Round only at boundaries, half-up, in minor units. Split remainders use largest remainder and sum
  to the total exactly. Minor units come from a currency table (JPY, KWD, crypto).

### 3.3 Schema

Table names are plural snake_case. Column-level definitions for every table are in
[`DATA_MODEL.md`](DATA_MODEL.md); the invariants in 3.4 are the rules those tables must satisfy.

### 3.4 Invariants

1. `sum(base_amount) = 0` for every transaction.
2. A transaction entirely in one currency also has `sum(amount) = 0`. Transactions that span
   currencies are balanced in `base_amount`; they do not require per-currency clearing.
3. For asset, liability, and equity accounts, posting currency equals account currency. Income and
   expense categories are currency-agnostic.
4. Postings are immutable. Description, payee, note, and tags may be edited in place. Changing an
   amount, account, or date creates a reversal plus a replacement transaction. Removing a
   transaction is a void (`voided_at`), never a hard delete.
5. Every balance change goes through the ledger service, including portfolio cash movements.
6. One receivable account per contact and currency; one budget per category, period, and start date;
   one generated occurrence per recurring rule and scheduled date; one price per instrument, date,
   and source.

---

## 4. Key mechanics

### 4.1 Group splits

Example: a $300 dinner, your share $100, Alice owes $200.

```
ledger_transaction "Dinner with friends" (kind=split)
  Bank                     -300
  Food                     +100   -- only your share is an expense
  Receivable: Alice        +200   -- asset, not income
```

Alice repays $80:

```
ledger_transaction "Alice repays"
  Bank                     +80
  Receivable: Alice        -80
```

If Alice never pays and you write it off:

```
ledger_transaction "Write off Alice"
  Bad Debt Expense         +20
  Receivable: Alice        -20
```

Rules:

- "Mark settled" creates a balanced transaction; a single posting is invalid.
- `split_details` holds the allocation and `split_settlements` links payments. The receivable balance
  is the source of truth; there is no `settled_amount` cache.
- Remainders use largest remainder: $100 in three is 33.34, 33.33, 33.33, assigned deterministically.
- Splits are recorded in the ledger base currency; multi-currency settlements carry an FX memo.
- "Someone else paid" uses a payable account, the same mechanism with the signs reversed.

### 4.2 Refunds

A refund is a linked transaction, not a reversal, unless it cancels the purchase.

- Partial refund: negative postings in the original category. A $50 refund on a $300 purchase posts
  `Food -50`, `Bank +50`; reports net the category and a refund is never income.
- Full cancellation: a reversal transaction linked with `reversal_of_id`, so both entries stay
  visible. Do not delete the original.
- `refund_of_id` points at the refunded transaction. Several partial refunds may share one original.
- A refund carries no receivable. When a split purchase is refunded, only your share is refunded;
  the receivable is settled by the contact paying you, or reversed as its own transaction.

### 4.3 Multi-currency

Foreign-currency accounts use base-currency valuation. FX impact is a report memo; there are no
revaluation or realized/unrealized FX gain/loss postings.

- Asset and liability accounts have a currency and hold balances in it.
- A transaction balances in base value (`sum(base_amount) = 0`); one entirely in a single currency
  also balances in that currency.
- A cross-currency transfer uses no FX clearing account. Converting 100 USD to 85 EUR at 1.176:

```
Bank USD   -100 USD   base -100
Bank EUR    +85 EUR   base +100
```

The base legs sum to zero and each account holds the correct currency balance.

- Do **not** post `Bank USD -100`, `Food EUR +85`, `FX Gain +15`; it mixes units and invents a gain.
- Foreign balances are valued at the current rate for net worth. The gap against historical
  `base_amount` is an FX memo, not a posting: ledger balances are historical, dashboard net worth is
  current.
- FX lookup: manual rate, then the provider, then the nearest prior date. Store the rate on the
  posting, flag stale rates, and carry weekend rates forward.

### 4.4 Recurring transactions

- `rrule` plus `dtstart` and an IANA timezone. Use `python-dateutil.rrule`.
- The worker runs hourly, computes due dates in the user's timezone, and creates normal transactions
  with `recurring_rule_id` and `scheduled_date`.
- The unique constraint on `(recurring_rule_id, scheduled_date)` makes retries idempotent.
- `catch_up` decides whether missed occurrences are all created or only the latest. Cap catch-up per
  run to avoid a burst after downtime.
- Editing a rule affects future occurrences only. Generated transactions are ordinary transactions;
  editing or voiding one does not change the rule.

### 4.5 Portfolio

- Holdings are derived from `investment_transactions`: sum quantity by instrument across all broker
  accounts in the ledger. The same instrument can be held at multiple brokers.
- Cost basis: average cost for display and P&L. Every trade, fee, tax, split, and broker transfer is
  recorded so FIFO lots can be replayed. Manual edits cannot erase the trade history. Cost basis is
  kept in the instrument currency; reports convert to the ledger base and label the rate used.
- Cash linkage: `broker_accounts.ledger_cash_account_id` points to a ledger asset account. Deposits,
  withdrawals, dividends, interest, fees, buys, and sells create a mirrored ledger transaction in the
  same database transaction.
- Buys and sells use an `investment_clearing` equity account so the ledger cash stays correct without
  double-counting securities. The clearing account is excluded from net worth.
- Net worth = ledger asset/liability balances + securities market value. Broker cash is already in
  the ledger, so do not add it again.
- Instrument identity: symbol + exchange, plus ISIN/FIGI when available. Provider symbols live in
  `instrument_aliases`; do not assume one vendor's ticker is global.
- Corporate actions are recorded as a manual adjustment transaction.
- Dividends store gross, taxes, and net. The ledger mirror is `Broker Cash +net`, `Tax Expense +tax`,
  `Dividend Income -gross`.

### 4.6 Performance and rebalancing

- External cash flows are deposits and withdrawals only. Dividends, interest, fees, and trades are
  internal.
- TWR: chain daily sub-period returns using snapshot market values and external flows. Report TWR in
  the ledger base currency; FX effects are included. Daily granularity is an approximation for
  intraday flows.
- Snapshots store `market_value`, `cash_value`, `cost_basis`, `net_external_flow`, and
  `is_complete`. Missing prices carry forward the last close; mark the snapshot incomplete and warn
  rather than silently producing a wrong return.
- XIRR: dated external cash flows plus final value, ACT/365, solved with a bracketed root finder.
  Handle no-solution and multiple-root cases; test against known answers.
- Aggregate snapshots (`scope='portfolio'`) are computed after broker snapshots. Use partial unique
  indexes because PostgreSQL treats NULLs as distinct in a normal unique constraint.
- Rebalancing: target allocation per ledger and asset class, current value across brokers, drift,
  suggested buy/sell amounts. Honor a cash buffer, drift threshold, and minimum trade size. The
  engine suggests; it never executes trades.

### 4.7 Market data

- `MarketDataProvider` interface with `get_quote` and `get_historical`, backed by one free adapter.
- Manual price entry is always available and takes precedence for that date. A nightly job must not
  overwrite a manual price.
- Cache quotes in Redis with a short TTL. Store daily closes in `prices` with source and fetch time.
- Respect provider terms and rate limits. Free tiers are not guaranteed; the app must work with
  manual prices and stale data.

---

## 5. Cross-cutting concerns

### 5.1 Internationalization

- English and `zh-Hans` through ARB files; adding a locale requires only new ARB files.
- The API returns ISO 8601 dates, UTC timestamps, ISO currency codes, and money as strings, never
  localized prose. Errors carry a stable code and params, for example
  `{ "error": { "code": "auth.invalid_credentials", "params": {} } }`; the client owns the message.
- The client uses `flutter_localizations`, `gen_l10n`, and `intl`, with no hardcoded strings and no
  string concatenation. Currency symbols, grouping, separators, and date order come from the locale,
  and amount input accepts the locale's decimal separator.
- `user_settings.locale`, `user_settings.timezone`, and `ledger.base_currency` are separate concerns;
  `display_currency` is optional for cross-ledger dashboards.
- Default categories carry stable keys (`category.food`) that the client localizes; user-created
  names are never translated.
- Category and payee names stay in plain text columns for full-text and pinyin search. Insets and
  alignments support RTL. Widget tests run in both locales with golden formatting tests.

### 5.2 Time and dates

- `user_settings.timezone` is an IANA zone. Set it at registration from the device, default `UTC`.
- `ledger_transactions.date` is a `DATE` in the user's local calendar. It is not a timestamp and must
  not shift when the server timezone changes.
- `created_at` and `updated_at` are `timestamptz` in UTC.
- Recurring rules and budget periods are evaluated in the user's timezone. Daily jobs run hourly or
  at a fixed UTC time and compute "today" per user.
- Price dates use the exchange's local trading date; store `fetched_at` for audit.

### 5.3 Auth and sessions

The client authenticates once, then sends a short-lived access token with every request. It refreshes
when a request returns 401 or before the 15-minute access token expires. Refresh tokens rotate on
each use, so a stolen token dies after one refresh, and reuse of a rotated token revokes the session
family.

![Authentication and session lifecycle](diagrams/auth-flow.png)

- Access token: HS256 JWT (15 minutes) with `sub`, `sid`, `iat`, `exp`, `jti`. Passwords hash with
  `pwdlib[argon2]` (Argon2id, length 8 to 128, no composition rules); emails are lowercased.
- Refresh token: opaque random value stored hashed in `refresh_sessions`, rotated on every use, with
  reuse detection. Logout and "log out everywhere" revoke the family, which also kills live access
  tokens because each request checks its `sid`.
- Endpoints: first-run setup, login (JSON and OAuth2 form for Swagger), refresh, logout,
  logout-all, `/me`.
- Single-user self-host: the first run creates the only admin and closes registration
  (`ALLOW_REGISTRATION=false`). The schema stays multi-user, so household instances work, and an
  admin CLI creates users and resets passwords.
- Login and registration are rate limited by IP and email. CORS uses exact origins from config,
  never `allow_origins=["*"]` with `allow_credentials=True`.
- 2FA, OIDC, and API keys are available.

### 5.4 API contract

The normative rules for paths, payloads, pagination, errors, idempotency, and versioning are in
[`API_STANDARD.md`](API_STANDARD.md), which follows the Google API Improvement Proposals with three
recorded departures. The design-level constraints that shape them:

- Success responses are plain resources; lists use `items` and `next_cursor`.
- Money and quantities are strings; currency is a separate field.
- Errors carry a stable code and params; the client localizes by code and never parses `message`.
- Transactions use cursor pagination by `(date, created_at, id)`. Config lists may use `limit` and
  `offset`.
- Idempotency: transactions and accounts accept client-generated UUIDs; other POSTs accept an
  `Idempotency-Key` header.
- All clients use Bearer tokens; the auth model is shared across platforms.
- OpenAPI operation ids are stable; the generated Dart client is regenerated after every contract
  change.

---

### 5.5 Audit, deletion, export, and backup

- Description, payee, note, and tags may be edited in place. Money, account, or date changes create a
  reversal plus a replacement transaction. Delete is a void, never a hard delete. Keep an audit log
  for auth and admin actions.
- Full export covers JSON with a schema version, plus CSV for transactions.
- Backups: a documented `pg_dump` and restore procedure, verified by a restore drill. A finance app
  without a restore path is not self-hosted, it is hostage.
- Account deletion exports first, then removes the user and their ledgers.

### 5.6 Observability

- Request id middleware, structured JSON logs, `/health` for liveness, `/ready` for database
  connectivity. Tokens, passwords, account numbers, and raw financial payloads never reach the logs.

### 5.7 Offline sync (append-only)

- Offline covers **creates** only: queued transactions and splits. Edits, voids, settlements, and
  config changes require the API.
- The client generates UUIDs; the server treats a repeated UUID as the same entity, so retries never
  duplicate. The outbox is ordered and retried with backoff, and a queued split is one atomic
  request.
- On reconnect the client pushes the outbox, then refreshes the ledger. There is no offline conflict
  resolution.
- Local data lives in Drift/SQLite with tokens in secure storage; a lost device's session can be
  revoked server-side.

---

## 6. Decisions

1. Expense tracking, group splits, and portfolio management share one ledger.
2. Personal, shared, and household ledgers; `ledger_access` scopes every query.
3. Offline creates only, with client UUIDs and an outbox; no offline edits, voids, or settlements.
4. Foreign-currency accounts are valued in the base currency; FX impact is a memo, never a posting.
5. Metadata edits in place; money, account, or date changes reverse and replace; delete is a void.
6. Average cost basis with a complete trade log, so FIFO lots can be replayed.
7. The Firebase app has no production data to migrate; it is a UI reference.
8. English and `zh-Hans` through ARB files; new locales need only new ARB files.
9. iOS, Android, desktop, and web; the API stays client-agnostic.
10. Single-user self-host: first run creates the admin, registration closes, schema stays multi-user.
11. Refunds are linked transactions with negative postings; a full cancellation is a reversal.
