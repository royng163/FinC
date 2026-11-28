# FinC System Design

System design for a self-hosted personal finance app with two domains:

1. **Expense tracking** (qianjiapp-style): accounts, categories, income/expense/transfers, budgets,
   recurring transactions, multi-currency, and group bill splitting.
2. **Portfolio management**: multiple brokers, instruments, trades, holdings, cost basis,
   performance, and rebalancing.

Goals: correct accounting, auditable data, self-hostable, API-first, usable in more than one
language. Non-goals: bank/broker API sync, tax filing, offline edits/voids, and a plugin system.
Decisions are recorded in section 6.

---

## 1. Architecture

Modular monolith. Bounded contexts are Python packages, layered as
`router (HTTP) -> service (domain logic) -> SQLAlchemy models/session`. There is no repository
abstraction.

```
[ Flutter app: iOS, Android, desktop, web ]
            | HTTPS (REST + OpenAPI)
       [ Caddy: TLS, static web build if any ]
            |
   [ FastAPI: auth, ledger, splits, portfolio, marketdata, reporting ]
            |                         |
     [ PostgreSQL ]            [ Redis ] -- [ ARQ worker ]
                                               recurring txns,
                                               quote fetch,
                                               performance snapshots
```

Stack decisions: see `TECH_STACK_ANALYSIS.md`.

---

## 2. Tenancy and ledger scope

A user can own or access multiple ledgers ("Personal", "Business", "Household"), including
shared and household ledgers.

- `ledger_access` carries one `owner` row per ledger.
- Every financial row carries `ledger_id`.
- Every request resolves the active ledger and verifies membership in `ledger_access`. `user_id` on
  rows means "created by", not "the isolation boundary".
- API resources are nested under `/api/v1/ledgers/{ledger_id}`. The client keeps an active ledger and
  sends its id explicitly; never infer it from a token claim that can go stale.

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

Consequences:

- Net worth = `sum(asset balances) + sum(liability balances)`. Liabilities are negative; do not
  subtract them again.
- Income reports = `-sum(income balances)`.
- A $10 expense from a bank account is `Bank -10`, `Food +10`.
- A $1,000 salary is `Bank +1000`, `Salary -1000`.
- A $100 transfer is `Bank -100`, `Cash +100`; no income or expense postings.

### 3.2 Money, currency, and rounding

- Amounts: `NUMERIC(20,6)`. Quantities: `NUMERIC(28,10)`. FX rates: `NUMERIC(20,10)`.
- API money values are JSON strings (`"100.50"`), not JSON numbers. Dart parses them with a decimal
  package. JSON floats lose precision and are not acceptable for money.
- Every posting stores `amount` in its currency, `base_amount` in the ledger base currency at the
  transaction date, and the `fx_rate` used. Historical reports must not re-convert old postings with
  today's rate.
- Round only at boundaries. Split remainders use largest-remainder allocation in currency minor
  units; the shares must sum to the total exactly. One rounding mode (half-up) is defined and tested.
- Currency minor units come from a currency table; do not assume two decimals (JPY, KWD, crypto).

### 3.3 Schema

Table names are plural snake_case. `transaction` is a SQL reserved word, so the ledger table is
`ledger_transactions`.

```sql
users(
  id uuid pk, email text unique, password_hash text, display_name text,
  is_active bool default true, is_admin bool default false,
  created_at timestamptz, updated_at timestamptz
)

user_settings(
  user_id uuid pk -> users,
  locale text not null default 'en',          -- BCP 47, e.g. en, zh-Hans
  timezone text not null default 'UTC',       -- IANA, e.g. Asia/Shanghai
  display_currency char(3) null,              -- cross-ledger dashboard; null = ledger base
  theme_mode text not null default 'system',  -- light, dark, system
  date_format text null,                      -- client preference, not used by the API
  fiscal_year_start_month int not null default 1,
  dashboard_widgets jsonb not null default '[]',
  created_at timestamptz, updated_at timestamptz
)

refresh_sessions(
  id uuid pk, user_id uuid -> users, family_id uuid not null,
  token_hash text unique not null, expires_at timestamptz not null,
  revoked_at timestamptz null, created_at timestamptz, last_used_at timestamptz null,
  user_agent text null, ip inet null
)

ledgers(
  id uuid pk, owner_id uuid -> users, name text not null, base_currency char(3) not null,
  archived_at timestamptz null, created_at timestamptz, updated_at timestamptz
)

ledger_access(
  ledger_id uuid -> ledgers, user_id uuid -> users,
  role text check (owner, editor, viewer), created_at timestamptz,
  primary key (ledger_id, user_id)
)

accounts(
  id uuid pk, ledger_id uuid -> ledgers, parent_id uuid null -> accounts,
  name text not null, type text check (asset, liability, income, expense, equity),
  subtype text null,                          -- cash, bank, credit_card, receivable, payable,
                                              -- broker_cash, category, investment_clearing, ...
  currency char(3) null,                      -- required for asset/liability/equity; null for
                                              -- income/expense categories
  contact_id uuid null -> contacts,           -- for receivable/payable accounts
  icon text null, color text null, sort_order int not null default 0,
  archived_at timestamptz null, created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, parent_id, name) nulls not distinct
)

ledger_transactions(
  id uuid pk,                                 -- client-generated UUID for idempotency
  ledger_id uuid -> ledgers,
  date date not null,                         -- local calendar date, not a timestamp
  description text not null, payee text null, note text null,
  kind text check (standard, transfer, split, investment, reversal),
  recurring_rule_id uuid null -> recurring_rules, scheduled_date date null,
  voided_at timestamptz null, reversal_of_id uuid null -> ledger_transactions,
  created_at timestamptz, updated_at timestamptz,
  unique (recurring_rule_id, scheduled_date)
  -- partial unique index: unique (reversal_of_id) where reversal_of_id is not null
)

postings(
  id uuid pk, transaction_id uuid -> ledger_transactions on delete restrict,
  account_id uuid -> accounts,
  amount numeric(20,6) not null,              -- signed, debit positive, in posting currency
  currency char(3) not null,
  base_amount numeric(20,6) not null,         -- signed, ledger base currency at transaction date
  fx_rate numeric(20,10) not null default 1,  -- base per posting currency
  created_at timestamptz
)

tags(id uuid pk, ledger_id uuid -> ledgers, name text not null, color text null,
     unique (ledger_id, lower(name)))

transaction_tags(transaction_id uuid -> ledger_transactions, tag_id uuid -> tags,
                 primary key (transaction_id, tag_id))

budgets(
  id uuid pk, ledger_id uuid -> ledgers, account_id uuid -> accounts,
  amount numeric(20,6) not null, currency char(3) not null,
  period text check (monthly, yearly), start_date date not null, end_date date null,
  created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, account_id, period, start_date)
)

recurring_rules(
  id uuid pk, ledger_id uuid -> ledgers, name text not null,
  rrule text not null, dtstart date not null, timezone text not null,
  template jsonb not null, template_version int not null default 1,
  next_run_date date not null, end_date date null,
  catch_up bool not null default true, active bool not null default true,
  created_at timestamptz, updated_at timestamptz
)

fx_rates(
  id uuid pk, date date not null, base_currency char(3), quote_currency char(3),
  rate numeric(20,10) check (rate > 0), source text not null, is_manual bool default false,
  fetched_at timestamptz,
  unique (date, base_currency, quote_currency, source)
)
```

Splits and contacts:

```sql
contacts(
  id uuid pk, ledger_id uuid -> ledgers, name text not null,
  email text null, phone text null, archived_at timestamptz null,
  created_at timestamptz, updated_at timestamptz
)

split_groups(id uuid pk, ledger_id uuid -> ledgers, name text not null,
             created_at timestamptz, updated_at timestamptz)

split_group_members(group_id uuid -> split_groups, contact_id uuid -> contacts,
                    primary key (group_id, contact_id))

split_details(
  id uuid pk, transaction_id uuid -> ledger_transactions, contact_id uuid -> contacts,
  receivable_account_id uuid -> accounts,
  share_amount numeric(20,6) not null, share_currency char(3) not null,
  share_type text check (equal, custom, percentage), share_percentage numeric(7,4) null,
  created_at timestamptz,
  unique (transaction_id, contact_id)
)

split_settlements(
  id uuid pk, split_detail_id uuid -> split_details,
  transaction_id uuid -> ledger_transactions,
  amount numeric(20,6) not null, currency char(3) not null, created_at timestamptz,
  unique (split_detail_id, transaction_id)
)
```

Portfolio:

```sql
broker_accounts(
  id uuid pk, ledger_id uuid -> ledgers, name text not null, broker text null,
  currency char(3) not null, ledger_cash_account_id uuid -> accounts,
  created_at timestamptz, updated_at timestamptz
)

instruments(
  id uuid pk, symbol text not null, name text not null,
  asset_class text check (equity, etf, bond, crypto, cash, reit, commodity, other),
  currency char(3) not null, exchange text null, isin text null, figi text null,
  created_at timestamptz, updated_at timestamptz,
  unique (symbol, exchange)
  -- partial unique index: unique (isin) where isin is not null
)

instrument_aliases(
  id uuid pk, instrument_id uuid -> instruments, provider text not null, symbol text not null,
  unique (provider, symbol)
)

investment_transactions(
  id uuid pk, broker_account_id uuid -> broker_accounts, instrument_id uuid -> instruments,
  type text check (buy, sell, dividend, interest, fee, deposit, withdrawal,
                   transfer_in, transfer_out, split, adjustment),
  trade_date date not null, settle_date date null,
  quantity numeric(28,10) not null default 0,  -- + buy/transfer_in, - sell/transfer_out
  price numeric(20,10) not null default 0,
  gross_amount numeric(20,6) not null default 0, -- signed cash before fees/taxes
  fees numeric(20,6) not null default 0,         -- positive
  taxes numeric(20,6) not null default 0,        -- positive
  net_amount numeric(20,6) not null default 0,   -- gross_amount - fees - taxes
  currency char(3) not null, fx_rate numeric(20,10) not null default 1,
  base_net_amount numeric(20,6) not null default 0,
  ledger_transaction_id uuid null -> ledger_transactions,
  transfer_group_id uuid null, note text null,
  created_at timestamptz, updated_at timestamptz
  -- partial unique index: unique (ledger_transaction_id) where ledger_transaction_id is not null
)

prices(
  id uuid pk, instrument_id uuid -> instruments, date date not null,
  close numeric(20,10) check (close >= 0), currency char(3) not null,
  source text not null, is_manual bool default false, fetched_at timestamptz,
  unique (instrument_id, date, source)
)

performance_snapshots(
  id uuid pk, ledger_id uuid -> ledgers, broker_account_id uuid null -> broker_accounts,
  scope text check (broker, portfolio), date date not null,
  market_value numeric(20,6), cash_value numeric(20,6), cost_basis numeric(20,6),
  net_external_flow numeric(20,6), currency char(3), is_complete bool default true,
  created_at timestamptz
)
-- partial unique indexes:
-- unique (ledger_id, date) where scope = 'portfolio'
-- unique (ledger_id, broker_account_id, date) where scope = 'broker'

target_allocations(
  id uuid pk, ledger_id uuid -> ledgers, asset_class text not null,
  target_pct numeric(7,4) check (target_pct >= 0 and target_pct <= 100),
  created_at timestamptz, updated_at timestamptz,
  unique (ledger_id, asset_class)
)
```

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

- "Mark settled" always creates a balanced transaction. A single posting is invalid.
- `split_details` stores the allocation. `split_settlements` links payments to details. The
  receivable account balance is the source of truth; do not store a second `settled_amount` cache.
- Split remainders use largest remainder. For $100 split three ways: 33.34, 33.33, 33.33, assigned
  deterministically.
- Splits are recorded in the ledger base currency. Multi-currency splits carry an FX memo on
  settlement.
- "Someone else paid, I owe my share" uses a payable account and the mirror transaction. It is the
  same mechanism with the signs reversed.

### 4.2 Multi-currency

Foreign-currency accounts use base-currency valuation. FX impact is a report memo; there are no
revaluation or realized/unrealized FX gain/loss postings.

- Asset and liability accounts have a currency and hold balances in that currency.
- Every posting stores `amount` in its currency, `base_amount` in the ledger base currency at the
  transaction date, and the `fx_rate` used. Historical reports use the stored rate.
- A transaction must balance in base value: `sum(base_amount) = 0`. A transaction entirely in one
  currency also balances in that currency.
- A cross-currency transfer does not use an FX clearing account. Converting 100 USD to 85 EUR
  at 1.176 USD/EUR:

```
Bank USD   -100 USD   base -100
Bank EUR    +85 EUR   base +100
```

The base legs sum to zero and each account holds the correct currency balance.

- Do **not** post `Bank USD -100`, `Food EUR +85`, `FX Gain +15`. It mixes units and invents a gain.
- Foreign balances are valued at the current rate for net worth and reports. The difference between
  historical `base_amount` and current value is an **FX memo**, not a ledger posting. Label the two
  numbers clearly: ledger balances are historical values, dashboard net worth is current value.
- FX lookup: manual rate first, then the configured provider, then the nearest prior date. Store the
  rate used on the posting. Flag stale rates. Weekend and holiday rates carry forward.
- Foreign-currency splits and settlements carry an FX memo and use the settlement rate recorded on
  the posting.

### 4.3 Recurring transactions

- `rrule` plus `dtstart` and an IANA timezone. Use `python-dateutil.rrule`.
- The worker runs hourly, computes due dates in the user's timezone, and creates normal transactions
  with `recurring_rule_id` and `scheduled_date`.
- The unique constraint on `(recurring_rule_id, scheduled_date)` makes retries idempotent.
- `catch_up` decides whether missed occurrences are all created or only the latest. Cap catch-up per
  run to avoid a burst after downtime.
- Editing a rule affects future occurrences only. Generated transactions are ordinary transactions;
  editing or voiding one does not change the rule.

### 4.4 Portfolio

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

### 4.5 Performance and rebalancing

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

### 4.6 Market data

- `MarketDataProvider` interface with `get_quote` and `get_historical`, backed by one free adapter.
- Manual price entry is always available and takes precedence for that date. A nightly job must not
  overwrite a manual price.
- Cache quotes in Redis with a short TTL. Store daily closes in `prices` with source and fetch time.
- Respect provider terms and rate limits. Free tiers are not guaranteed; the app must work with
  manual prices and stale data.

---

## 5. Cross-cutting concerns

### 5.1 Internationalization

- **Languages:** English and `zh-Hans` through ARB files and locale-aware formatting; adding a
  locale requires only new ARB files.
- **Backend:** return ISO 8601 dates, UTC timestamps, ISO currency codes, and money as strings. Do
  not return localized prose. Errors carry a stable code and params, for example
  `{ "error": { "code": "auth.invalid_credentials", "params": {} } }`. The client owns the message.
- **Client:** `flutter_localizations` plus `gen_l10n` and ARB files. No hardcoded user-facing
  strings. Use `intl` for dates, numbers, and currency. Use placeholders and plural syntax, not
  string concatenation.
- **Formatting:** currency symbols, grouping, decimal separators, and date order come from the
  locale, not from hardcoded patterns. Amount input must accept the locale's decimal separator.
- **Data:** `user_settings.locale`, `user_settings.timezone`, and `ledger.base_currency` are separate
  concerns. `display_currency` is optional for cross-ledger dashboards.
- **Seed data:** default categories have stable keys (for example `category.food`), and the client
  localizes them. User-created category names are never translated.
- **Search:** category and payee names are stored in normal text columns for full-text and pinyin
  search.
- **Layout:** directional insets and alignments support RTL locales.
- **Testing:** widget tests in English and `zh-Hans`, with golden tests for currency and date
  formatting.

### 5.2 Time and dates

- `user_settings.timezone` is an IANA zone. Set it at registration from the device, default `UTC`.
- `ledger_transactions.date` is a `DATE` in the user's local calendar. It is not a timestamp and must
  not shift when the server timezone changes.
- `created_at` and `updated_at` are `timestamptz` in UTC.
- Recurring rules and budget periods are evaluated in the user's timezone. Daily jobs run hourly or
  at a fixed UTC time and compute "today" per user.
- Price dates use the exchange's local trading date; store `fetched_at` for audit.

### 5.3 Auth and sessions

- Access tokens use PyJWT; password hashing uses `pwdlib[argon2]`.
- Access token: short-lived JWT (15 minutes), HS256, with `sub`, `sid`, `iat`, `exp`, `jti`.
- Refresh token: opaque random token, stored hashed in `refresh_sessions`, rotated on every use.
  Reuse detection revokes the session family. This enables logout and "log out everywhere".
- Endpoints: first-run setup, login (JSON and OAuth2 form for Swagger), refresh, logout, `/me`.
- Deployment model: single-user self-host. The first run creates one admin user; registration is
  then closed by default (`ALLOW_REGISTRATION=false`). The schema is multi-user, so household
  instances are supported. An admin CLI creates users and resets passwords.
- CORS: exact origins from config. Never combine `allow_origins=["*"]` with
  `allow_credentials=True`.
- Rate limit login and registration by IP and email.
- Password policy: length 8 to 128, no composition rules, Argon2id. Normalize email to lowercase.
- 2FA, OIDC, and API keys are available.

### 5.4 API contract

- Plain resources, no global `{data, meta}` envelope. A list response is
  `{ "items": [...], "next_cursor": "..." }`.
- Money and quantities are strings; currency is a separate field.
- Errors use a stable code and params. Validation errors are normalized to the same shape.
- Transactions use cursor pagination by `(date, created_at, id)`. Config lists may use limit/offset.
- Idempotency: transactions and accounts accept client-generated UUIDs. Other POSTs accept an
  `Idempotency-Key` header. Retries and offline replays must not double-post.
- All clients use Bearer tokens; the auth model is shared across platforms.
- OpenAPI operation ids are stable; the generated Dart client is regenerated after every contract
  change.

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
  connectivity.
- Do not log tokens, passwords, full account numbers, or raw financial payloads.
- Structured JSON logs, request ids, `/health`, and `/ready` are in place.

### 5.7 Offline sync (append-only)

- Offline support covers **creates** only: new transactions and splits can be queued. Edits, voids,
  settlements, and account, category, or budget changes require the API.
- The client generates UUIDs for queued entities. The server treats a repeated UUID as the same
  entity and returns it instead of creating a duplicate.
- The outbox is ordered and retried with backoff. A queued split is one atomic request, not several
  independent row writes.
- On reconnect: push the outbox first, then refresh the affected ledger with a full refresh.
- There is no offline conflict resolution; the absence of offline updates keeps the design
  tractable.
- Local data at rest: Drift/SQLite, tokens in secure storage. A lost device's server session can be
  revoked.

---

## 6. Decisions

1. **Scope:** expense tracking, group splits, and portfolio management share one ledger.
2. **Ledgers:** personal, shared, and household ledgers; `ledger_access` scopes every query.
3. **Offline:** append-only creates only, with client UUIDs and an outbox. No offline edits, voids,
   settlements, or conflict resolution.
4. **Multi-currency:** foreign-currency accounts with base-currency valuation; FX impact is a report
   memo, with no revaluation or realized/unrealized FX P&L postings.
5. **Editing:** metadata edits in place; amount, account, or date changes create a reversal plus a
   replacement; delete is a void.
6. **Cost basis:** average cost with a complete trade log; FIFO lots can be replayed.
7. **Legacy data:** the Firebase app has no production data to migrate. It is a UI reference only.
8. **Language:** English and `zh-Hans` through ARB files; adding a locale requires only new ARB files.
9. **Platform:** iOS, Android, desktop, and web; the API stays client-agnostic.
10. **Deployment:** single-user self-host. First run creates the admin; registration is closed by
    default. The schema stays multi-user.
