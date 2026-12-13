# Features and Scope

FinC is a self-hosted personal finance app covering expense tracking, group bill splitting, and
multi-broker portfolio management. It is API-first, localized, and built on a double-entry ledger.

## 1. Scope

Expense tracking and portfolio management share one ledger. The app runs as a single-user self-host
on a multi-user schema with `ledger_access` scoping every financial row. Offline writes are
append-only creates of transactions and splits.

## 2. Foundation

- **i18n/l10n:** English and `zh-Hans` through ARB and `gen_l10n`, locale-aware dates, numbers, and
  currency, with no hardcoded strings. The backend returns error codes, not localized prose.
- **Timezone and dates:** IANA timezone in settings; transaction `date` is a local `DATE`;
  timestamps are UTC.
- **Money contract:** `Decimal`/`NUMERIC`, money as JSON strings, currency minor units,
  largest-remainder splits, one rounding mode.
- **Idempotency:** client-generated UUIDs for transactions and accounts; retries cannot double-post.
- **Offline create queue:** Drift local store and an append-only outbox for new transactions and
  splits.
- **Ledger scope:** `ledger_access` on every query; authorization tests deny cross-ledger access.
- **Immutable ledger:** metadata edits in place, money changes via reversal, delete is a void, and an
  audit trail for admin actions.
- **Export and backup:** full JSON export with a schema version, CSV transactions, and a tested
  `pg_dump`/restore procedure.
- **Auth sessions:** refresh rotation, logout, `/me`, first-run admin setup, registration closed
  after the first user, and admin password reset.
- **Design tokens:** light/dark theme, accessible contrast, no hardcoded colors in widgets.

## 3. Expense tracking

### Auth and users

- User registration endpoint with email and password (`POST /api/v1/auth/register`)
- Login and refresh tokens (`POST /api/v1/auth/login`, `/refresh`)
- Argon2 password hashing
- First-run admin setup and registration closure after the first user
- `/me`, logout, logout all sessions
- Refresh token rotation and reuse detection
- User settings: locale, timezone, display currency, theme, fiscal year
- Admin user management and password reset via CLI
- Rate limiting on login and registration
- Delete account with export-first confirmation
- 2FA

### Ledger core

- Account CRUD: asset, liability, income, expense, equity
- Hierarchical categories (`parent_id`)
- Transaction and posting creation with the zero-sum invariant
- Balance calculation per account
- Net worth
- Transfers between accounts
- Tags
- Void/reversal flow
- Refunds linked to the original transaction, with full cancellation as a reversal
- Ledger switcher and ledger settings
- Default chart of accounts for new ledgers, with stable category keys

### Expense UX

- Transaction list with date, account, category, tag, and type filters
- Cursor pagination
- Transaction detail
- Add/edit transaction with calculator input and locale-aware amount parsing
- Category management
- Tag management
- Quick entry and payee autocomplete

### Group splits

- Contacts
- Split groups and members
- Split entry: equal, custom, percentage
- Receivable tracking per contact
- Partial settlement and settlement allocation
- Write-off flow
- Receivables dashboard
- Multi-currency splits and settlements

### Recurring transactions

- Recurring rule CRUD with RRULE
- Worker materializes due transactions idempotently
- Catch-up policy and cap
- Upcoming transactions preview
- Recurring splits

### Budgets

- Budget CRUD per category and period
- Spent vs limit, including child categories
- In-app budget alerts
- Rollover and custom period start
- Email/push notifications

### Multi-currency

- FX rate storage with source and manual override
- FX rate lookup with nearest-prior fallback
- Foreign-currency accounts with balances in their own currency
- `base_amount` and the rate used on every posting
- Base-currency reports and net worth
- FX impact shown as a report memo, not a ledger posting
- Foreign-currency splits and settlements

### Credit cards

- Credit card account as a liability
- Payment as a transfer
- Outstanding balance
- Statement cycles, due dates, minimum payment

## 4. Portfolio

### Portfolio core

- Broker account CRUD
- Instrument CRUD with symbol, exchange, currency, ISIN/FIGI
- Provider symbol aliases
- Investment transactions: buy, sell, dividend, interest, fee, deposit, withdrawal, transfer
- Holdings derived from trades across all brokers
- Average cost basis, backed by a complete trade log
- Ledger cash linkage and investment clearing account
- Manual price entry

### Market data

- `MarketDataProvider` interface
- One free adapter
- Price cache and daily close job
- Manual price precedence
- Additional adapters
- Benchmark prices

### Performance and rebalancing

- Daily performance snapshots per broker and aggregate
- TWR
- XIRR
- Target allocation CRUD
- Rebalancing suggestions with drift threshold, cash buffer, and minimum trade
- Risk analysis and benchmark comparison
- FIFO lots and tax reports

### Reporting

- Dashboard: net worth, recent transactions, receivables
- Expense by category
- Income vs expense
- Cashflow over time
- Net worth trend
- Portfolio allocation
- Portfolio performance
- Export report data (CSV/JSON)

## 5. Client

- Flutter project with bundle id, flavors, and CI
- Riverpod, go_router, dio, `flutter_secure_storage`, Drift
- Generated Dart client from OpenAPI
- First-run server URL setup for self-hosting
- i18n setup, English and `zh-Hans` strings, locale selection
- Light/dark theme from design tokens
- Auth screens, first-run setup, session restore
- Ledger switcher
- Accounts, categories, transactions, splits
- Portfolio and reports
- Offline read cache and append-only outbox for new transactions and splits
- iOS, Android, web, and desktop builds
- Biometric app lock

## 6. Infrastructure

- Docker Compose dev and prod variants
- Migrations run on deploy
- Health and readiness endpoints
- Structured logs and request ids
- GitHub Actions: backend lint/type/test, client analyze/test, Docker build
- Dependency audit (`pip-audit`, `uv audit`)
- Backups and restore drill
- Seed/demo data script
- Caddy TLS configuration with a real domain
- Metrics and tracing

## 7. Additional capabilities

- Bill/receipt images with attachment upload from mobile
- CSV/OFX import
- Rules and auto-categorization
- Payee autocomplete and quick-entry templates
- Piggy banks and savings goals
- Loan/mortgage tracking
- Realized P&L and tax reports
- Watchlists and dividend projections
- 2FA, OIDC/SSO, API keys, session management
- Calendar view
- Full-text and pinyin search
- Shared/household ledgers

## 8. Differentiators

1. One double-entry ledger for expenses, receivables, cash, and investments.
2. Group splitting where only your share is an expense and settlements never become income.
3. Multi-broker portfolio with TWR/XIRR and rebalancing suggestions.
4. Self-hosted, API-first, i18n-ready, with a real export path.
