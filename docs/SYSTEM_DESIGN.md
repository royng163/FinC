# FinC — System Design (Merged Final)

## Context

Self-hosted personal finance app, built from scratch to demonstrate industry-standard engineering. Two domains:

1. **Expense tracking** modeled on Qianji (accounts/wallets, categories, income/expense/transfer transactions, budgets, recurring, multi-currency). Plus a key extension: **group bill splitting** — when I pay a full dinner bill for a group, only my share counts as an expense; the rest is tracked as money owed back to me (a receivable) and must NOT distort income/expense or net worth.
2. **Portfolio management** — broker account management, investment transaction recording, performance computation (time-weighted and money-weighted returns), and rebalancing suggestions against target asset-class allocations.

Stack: **FastAPI (Python) + PostgreSQL + Flutter + multi-user JWT + pluggable free market-data adapter** (see `TECH_STACK_ANALYSIS.md`). Mobile-first, API-first so web/desktop follow from the same backend and largely the same Flutter codebase. Docker self-hostable.

**Central decision**: use a **double-entry ledger** as the accounting core, presented behind a simple single-entry-feeling UX (the GnuCash/Beancount/Ledger approach). It is industry-standard, auditable, and makes transfers, reimbursements, and the group-split requirement balance by construction rather than via special cases.

---

## High-level architecture

**Modular monolith** (FastAPI), bounded contexts as Python packages, expandable to separate services later. Layered per module: `router (HTTP) -> service (domain logic) -> repository (SQLAlchemy) -> models`.

```
[ Flutter app: iOS/Android now, web/desktop later ]
            | HTTPS (REST + OpenAPI)
       [ Reverse proxy: Caddy/Traefik (TLS) ]
            |
   [ FastAPI app (Uvicorn/Gunicorn) ]
     modules: auth, ledger, splits, portfolio, marketdata, reporting
            |                         |
     [ PostgreSQL ]            [ Redis ] -- [ Worker (ARQ) ]
                                              recurring txns,
                                              quote fetch, perf snapshots
```

### Backend tech
- **FastAPI** + **Pydantic v2** + **SQLAlchemy 2.0 async** + **Alembic** migrations.
- **PostgreSQL**. All monetary values `NUMERIC` mapped to Python `Decimal` — never float.
- **Redis** + **ARQ** for scheduled/background jobs.
- **Auth**: OAuth2 password flow, JWT access + refresh, `argon2` hashing (passlib). OIDC pluggable later.
- **Math**: `numpy`/`scipy` for XIRR (money-weighted) and rebalancing; Decimal logic for TWR sub-period chaining.
- **OpenAPI** auto-generated -> Dart client generated for Flutter (contract-first).
- **Testing**: pytest + pytest-asyncio, factory fixtures, `testcontainers` for real Postgres.
- Tooling: `ruff`, `mypy`, `pre-commit`.

### Client tech (Flutter)
- **Riverpod** (state), **go_router** (nav), **dio** + **openapi-generator** Dart client, **drift** (SQLite) offline cache, **freezed** models.
- Single codebase: iOS/Android now; `flutter build web` + desktop later, no API changes.

### Infra / self-host
- **Docker Compose**: `api`, `worker`, `db` (postgres), `redis`, `proxy` (Caddy auto-TLS), optional `web` (built Flutter web). One `docker compose up`.
- **GitHub Actions** CI: lint, type-check, test (testcontainers), build images.
- Observability: `structlog` JSON logs, `/health` + `/metrics` (Prometheus), OpenTelemetry optional.
- Config via env (`pydantic-settings`), secrets out of repo.

---

## Data model

### Multi-tenancy

Every domain row carries `user_id`. All repository queries filtered by authenticated user.

**Shared ledgers** (v1: per-user, v2: shared):
```sql
ledger(id, user_id, name, base_currency, created_at, archived)
-- v2: add ledger_access table for shared ledgers
ledger_access(id, ledger_id, user_id, role ENUM(owner, editor, viewer), created_at)
```

Multiple ledgers per user: "Personal", "Business", "Household" — each with its own chart of accounts, transactions, and balances.

### Ledger core (double-entry)

Categories are not separate from accounts — they are income/expense accounts. UX hides this; engine relies on it.

```
users(id, email, password_hash, display_name, base_currency, created_at)

account(
  id, ledger_id, user_id, name,
  type ENUM(asset, liability, income, expense, equity),
  subtype ENUM(cash, bank, credit_card, receivable, payable, category, broker_cash, ...),
  currency, icon, color, archived, parent_id,  -- parent_id => category tree
  sort_order, created_at, updated_at
)

transaction(
  id, ledger_id, user_id, date, description, payee, note,
  kind ENUM(standard, transfer, split, investment_link),  -- UX hint only
  created_at
)

posting(                       -- double-entry lines
  id, transaction_id, account_id,
  amount NUMERIC,              -- signed
  currency,
  created_at
)
-- INVARIANT: per transaction, sum(amount) == 0 within each currency
-- (cross-currency via an FX clearing posting). Enforced in service layer + DB check.

tag(id, ledger_id, user_id, name, color)
transaction_tag(transaction_id, tag_id)

budget(id, ledger_id, user_id, account_id /*expense category*/, period ENUM(monthly, yearly), amount NUMERIC, currency, start_date, created_at)

recurring_rule(id, ledger_id, user_id, template_json JSONB, rrule TEXT, next_run DATE, active BOOLEAN, created_at)

fx_rate(id, date, base_ccy, quote_ccy, rate NUMERIC, source, created_at)
```

**Account balance** = sum of its postings (optional periodic snapshot for speed). **Net worth** = sum(asset balances) - sum(liability balances).

### Group split feature (the differentiator)

Pure double-entry. No special table needed beyond a `receivable` account + split metadata.

Example: I pay **$300** dinner; my share **$100**, friends owe **$200**.

```
transaction "Dinner with friends" (kind=split)
  posting: Bank (asset, cash)          -300   -- real cash out
  posting: Food (expense, category)    +100   -- only MY share hits expenses
  posting: Receivable: Friends (asset) +200   -- owed back, NOT income/expense
-- sums to 0
```

Effect: cash -300, expense +100, net worth unchanged by the $200 (cash -200 offset by receivable +200). Friend repays $80:

```
transaction "Alice repays" (kind=standard)
  posting: Bank (asset)        +80
  posting: Receivable: Friends -80   -- settles debt; NOT income
```

A thin **split helper** stores per-participant breakdown for UX:

```
split_detail(
  id, transaction_id,
  participant_name, participant_id,
  share_type ENUM(equal, custom, percentage),
  share_amount NUMERIC,
  share_percentage NUMERIC,
  settled_amount NUMERIC DEFAULT 0,
  is_settled BOOLEAN DEFAULT FALSE,
  settled_at TIMESTAMP,
  created_at
)
```

Generalizes to "someone else paid, I owe my share" (payable/liability) and equal/percentage/itemized splits.

### Portfolio context

Separate bounded context, linked to the ledger for cash movements so net worth stays unified.

```
broker_account(id, ledger_id, user_id, name, broker, currency, ledger_cash_account_id, created_at, updated_at)

instrument(id, symbol, name,
           asset_class ENUM(equity,etf,bond,crypto,cash,reit,commodity,other),
           currency, exchange, isin, created_at)

investment_transaction(
  id, broker_account_id, user_id, instrument_id,
  type ENUM(buy, sell, dividend, interest, fee, deposit, withdrawal, split_adj, transfer),
  trade_date, settle_date, quantity NUMERIC, price NUMERIC, fees NUMERIC,
  amount NUMERIC, currency, note, created_at
)

price(id, instrument_id, date, close NUMERIC, source, UNIQUE(instrument_id, date))

target_allocation(id, user_id, asset_class, target_pct NUMERIC, created_at, updated_at)

performance_snapshot(id, user_id, broker_account_id NULL, date,
                     market_value NUMERIC, cost_basis NUMERIC, net_cashflow NUMERIC,
                     created_at)  -- daily, for TWR
```

- **Holdings/positions** derived from `investment_transaction` (quantity, cost basis). Cost-basis method configurable (average cost default; FIFO lots later).
- **Cash linkage**: deposits/withdrawals/dividends mirror into ledger postings on `broker_cash` account, keeping one net-worth number across both domains (loose coupling on write).

**Portfolio spans multiple broker accounts.** The same instrument (e.g., AAPL) can be held in different brokers. Portfolio-level aggregations query across all broker_accounts:

```sql
-- Total AAPL across all brokers
SELECT instrument_id, SUM(quantity) as total_quantity, SUM(cost_basis) as total_cost
FROM holdings_view
WHERE user_id = ? AND instrument_id = ?
GROUP BY instrument_id;

-- Portfolio allocation across all brokers
SELECT i.asset_class, SUM(h.market_value) as class_value
FROM holdings_view h
JOIN instrument i ON h.instrument_id = i.id
WHERE h.user_id = ?
GROUP BY i.asset_class;

-- Performance across entire portfolio (not per-broker)
SELECT * FROM performance_snapshot
WHERE user_id = ? AND broker_account_id IS NULL;  -- aggregated snapshots
```

The `performance_snapshot` table stores both per-broker and aggregate snapshots (`broker_account_id NULL` = aggregate). Daily worker computes aggregate after processing each broker.

---

## Key feature designs

### Expense tracking (Qianji parity)

- Accounts/wallets, hierarchical income+expense categories, transfers (two postings, no P&L), multi-currency via `fx_rate`.
- Budgets per category/period with spent-vs-limit reporting.
- Recurring transactions via `recurring_rule` + `rrule`; worker materializes due ones daily.
- Reporting: spend by category/time, income vs expense, cashflow, net-worth trend — SQL aggregates over postings.

### Recurring transactions

```
recurring_rule(
  id, ledger_id, user_id,
  template_postings JSONB,  -- the posting template
  rrule TEXT,               -- iCalendar RRULE (FREQ=WEEKLY;BYDAY=MO,WE,FR)
  next_run DATE,
  active BOOLEAN
)
```

Worker runs daily, finds rules where `next_run <= today`, creates real `transaction` + `posting` records from template, advances `next_run` by RRULE. Supports: daily, weekly, monthly, yearly, custom patterns.

### Multi-currency

```
fx_rate(id, date, base_ccy, quote_ccy, rate NUMERIC, source)
```

- Cross-currency transaction example: I pay $100 USD for a meal in EUR (85 EUR)
  ```
  posting: Bank USD (asset)     -100
  posting: Food EUR (expense)    +85
  posting: FX Gain/Loss (equity) +15  -- currency difference
  -- sums to 0 across currencies
  ```
- FX rates stored in database, fetched from free API or manual entry
- Currency gain/loss tracked automatically in equity account

### Group split UX flow

**Recording a split expense:**
1. User taps "Add Transaction" and enters total amount ($300)
2. User toggles "Split Bill" switch
3. User selects or creates a Split Group (e.g., "Office Lunch Crew")
4. App auto-populates participants from the group
5. User chooses split type: Equal / Custom / Percentage
6. For Equal: $300 / 3 = $100 each (user's share shown prominently)
7. For Custom: user assigns specific amounts ($150, $75, $75)
8. For Percentage: user assigns percentages (50%, 25%, 25%)
9. User can add/remove participants, set zero-share (treating someone)
10. Save: creates transaction + postings (Bank -300, Food +100, Receivable +200)

**Settling a receivable:**
1. On Dashboard, user sees "Receivables: Alice owes $75, Bob owes $75"
2. User taps on Alice's name
3. Options:
   a. "Mark as settled" -- Alice paid you cash, just mark it done (creates posting: Receivable -75)
   b. "Record transfer" -- Create a transfer transaction AND mark as settled
4. After settling: Alice's receivable = $0, net worth unchanged

**Calculation:**
- Reports, charts, and dashboard all use postings (not a derived `effectiveAmount`)
- Receivable balance per person = sum of unsettled shares across all transactions
- Budget tracking uses actual expense postings (so splitting doesn't inflate budget usage)

### Portfolio performance

- **TWR (time-weighted)**: chain daily sub-period returns from snapshots, neutralizing cashflow timing. "How did the investments perform."
- **MWR / XIRR (money-weighted)**: dated cashflows -> solve IRR with `scipy.optimize` (Newton + bisection fallback). "What return did I actually earn given my contribution timing."
- Per broker-account and aggregate; realized/unrealized P&L; current value via latest `price`.
- Daily snapshot job records market value + cost basis + net cashflow.

### Rebalancing

- Input: `target_allocation` per asset class. Compute current value per class -> current % -> drift vs target.
- Output: suggested buy/sell amounts to reach targets, honoring available cash + optional drift threshold / min-trade size. Pure function over holdings+prices+targets (`numpy`); suggests, does not auto-execute.

### Market data (pluggable)

- `MarketDataProvider` interface (`get_quote`, `get_historical`). Adapters: yfinance, Finnhub, Alpha Vantage (free tiers) — Strategy pattern, config-selected.
- Redis-cached quotes; daily-close fetch job writes `price`. **Manual price entry always available** as fallback.

---

## Navigation structure

```
Shell (Bottom Navigation):
  1. Dashboard (net worth, recent transactions, receivables summary)
  2. Transactions (expense/income list with filters)
  3. Portfolio (holdings, performance, allocation charts)
  4. Profile/Settings

Routes:
  /dashboard
  /dashboard/receivables
  /transactions
  /transactions/add
  /transactions/add/split
  /transactions/:id
  /transactions/:id/edit
  /transactions/:id/settle
  /portfolio
  /portfolio/:id
  /portfolio/:id/rebalance
  /portfolio/:id/performance
  /brokers
  /brokers/add
  /brokers/:id
  /brokers/:id/holdings/add
  /brokers/:id/trades/add
  /split-groups
  /split-groups/add
  /split-groups/:id/edit
  /categories
  /tags
  /budgets
  /budgets/add
  /ledgers (switch/manage ledgers)
  /ledgers/add
  /settings
  /auth/signin
  /auth/register
```

---

## Project structure

```
backend/
  app/
    core/        config, security (jwt/argon2), db session, deps
    auth/        router, service, models, schemas
    ledger/      accounts, transactions, postings, budgets, recurring, fx
    splits/      split helper + split_detail
    portfolio/   brokers, instruments, investment txns, holdings, performance, rebalance
    marketdata/  provider interface + adapters + cache
    reporting/   aggregate report endpoints
    worker/      arq tasks
    main.py
  alembic/
  tests/
  pyproject.toml  Dockerfile
client/          Flutter app (lib/features/{auth,ledger,splits,portfolio,...})
deploy/          docker-compose.yml, Caddyfile, .env.example
.github/workflows/ci.yml
docs/            SYSTEM_DESIGN.md, TECH_STACK_ANALYSIS.md
```

---

## Implementation roadmap (milestones)

1. **Foundation**: repo, Docker Compose (api+db+redis), FastAPI skeleton, SQLAlchemy+Alembic, `users` + JWT auth, CI, health/metrics.
2. **Ledger core**: accounts, categories, transactions+postings with zero-sum invariant, transfers, balances, net worth. Invariant tests.
3. **Expense UX**: budgets, recurring (worker), tags, multi-currency + fx, reporting endpoints.
4. **Group split**: split service, `split_detail`, settlement flow, receivable accounts. Tests proving expense = my share only and net-worth correctness.
5. **Portfolio core**: brokers, instruments, investment transactions, derived holdings + cost basis, ledger cash linkage.
6. **Market data**: provider interface + one free adapter + Redis cache + manual entry + daily price job.
7. **Performance + rebalancing**: snapshots job, TWR, XIRR, rebalancing suggester.
8. **Flutter client**: generate Dart client from OpenAPI, auth, ledger entry+list, split UI, portfolio dashboard, offline cache.
9. **Polish**: reporting dashboards, observability, docs, seed/demo data.

---

## Verification

- **Backend tests** (`pytest` + testcontainers Postgres):
  - Ledger invariant: every transaction's postings sum to zero per currency.
  - Split case: $300 dinner, $100 mine -> expense total == $100, receivable == $200, net-worth delta correct; repayment reduces receivable, adds no income.
  - Transfer: no P&L / net-worth change.
  - Multi-currency: cross-currency transaction posts correctly, FX gain/loss recorded.
  - Recurring: worker materializes due transactions, advances next_run.
  - Portfolio: holdings/cost basis from known sequence; TWR on hand-computed scenario; XIRR against known-answer cashflows; rebalancing reaches target % within tolerance.
- **API contract**: OpenAPI generates cleanly; generated Dart client compiles.
- **End-to-end manual**: `docker compose up`; create user -> add accounts -> log expense -> log split dinner + repayment (verify balances/expense) -> add broker + buys + dividend -> fetch quotes -> view performance + rebalancing. Drive via Flutter or Swagger UI.
- **CI green**: ruff, mypy, tests on push.

---

## Feature requirements

See [FEATURES.md](FEATURES.md) for complete feature list with prioritization.

### MVP (Phase 1)
Core expense tracking, portfolio management, bill splitting, recurring transactions, multi-currency, market data, performance/rebalancing, reporting, Docker deployment.

### Phase 2 (After MVP)
Bill images, rules/auto-categorization, piggy banks, import/export, 2FA, dark mode, watchlists, FIFO lots.

### Phase 3 (Future)
Shared ledgers, recurring splits, plugin system, bank/broker API integrations, web/desktop builds, tax reports.
