# Features and Scope

Status date: 2026-10-25. **Done** means implemented and tested in this repository. **Partial** means
some code exists but the user-facing flow is incomplete. Everything else is planned.

## 1. Scope decisions

Both domains are in scope, with a longer timeline than the original 10 weeks. Expense tracking plus
splits ships first:

1. Auth -> ledger core -> expense UX -> splits -> i18n/export -> recurring/budgets ->
   multi-currency -> portfolio -> market data -> performance -> rebalancing.
2. Portfolio is not dropped; it is sequenced after the expense flow is usable.
3. Single-user self-host in v1; the schema stays multi-user and `ledger_access` is present.
4. Offline creates are append-only. Offline edits, voids, and settlements are later.
5. Do not build the client before the ledger contract is stable.

Track B (portfolio first) is no longer the plan. It remains a useful ordering only if the expense
flow stalls.

## 2. Foundation before UI

These are cheap now and expensive later. Treat them as MVP even if the UI comes later.

- [ ] **i18n/l10n:** English first, ARB + `gen_l10n`, locale-aware dates/numbers/currency, no
      hardcoded strings. Backend returns error codes, not localized prose. `zh-Hans` is additive.
- [ ] **Timezone and dates:** IANA timezone in settings; transaction `date` is a local `DATE`;
      timestamps are UTC.
- [ ] **Money contract:** `Decimal`/`NUMERIC`, money as JSON strings, currency minor units,
      largest-remainder splits, one rounding mode.
- [ ] **Idempotency:** client-generated UUIDs for transactions and accounts; retries cannot
      double-post.
- [ ] **Offline create queue:** Drift local store and an append-only outbox for new transactions and
      splits. No offline edits, voids, or settlements.
- [ ] **Ledger scope:** `ledger_access` from day one; authorization tests for cross-ledger access.
- [ ] **Immutable ledger:** metadata edits in place, money changes via reversal, delete is a void;
      audit trail for admin actions.
- [ ] **Export and backup:** full JSON export with a schema version, CSV transactions, tested
      `pg_dump`/restore procedure.
- [ ] **Auth sessions:** refresh rotation, logout, `/me`, first-run admin setup, registration closed
      after the first user, admin password reset.
- [ ] **Design tokens:** light/dark theme, accessible contrast, no hardcoded colors in widgets.

## 3. Track A: expense tracking + splits

### Auth and users

- [x] User registration endpoint with email and password (`POST /api/v1/auth/register`)
- [x] Login and refresh tokens (`POST /api/v1/auth/login`, `/refresh`)
- [x] Argon2 password hashing
- [x] First-run admin setup and registration closure after the first user
- [x] `/me`, logout, logout all sessions
- [x] Refresh token rotation and reuse detection
- [ ] User settings: locale, timezone, display currency, theme, fiscal year
- [ ] Admin user management and password reset via CLI
- [ ] Rate limiting on login and registration
- [ ] Delete account with export-first confirmation
- [ ] 2FA (Phase 2)

### Ledger core

- [ ] Account CRUD: asset, liability, income, expense, equity
- [ ] Hierarchical categories (`parent_id`)
- [ ] Transaction and posting creation with the zero-sum invariant
- [ ] Balance calculation per account
- [ ] Net worth
- [ ] Transfers between accounts
- [ ] Tags
- [ ] Void/reversal flow
- [ ] Ledger switcher and ledger settings
- [ ] Default chart of accounts for new ledgers, with stable category keys

### Expense UX

- [ ] Transaction list with date, account, category, tag, and type filters
- [ ] Cursor pagination
- [ ] Transaction detail
- [ ] Add/edit transaction with calculator input and locale-aware amount parsing
- [ ] Category management
- [ ] Tag management
- [ ] Quick entry and payee autocomplete (Phase 2)

### Group splits

- [ ] Contacts
- [ ] Split groups and members
- [ ] Split entry: equal, custom, percentage
- [ ] Receivable tracking per contact
- [ ] Partial settlement and settlement allocation
- [ ] Write-off flow
- [ ] Receivables dashboard
- [ ] Multi-currency splits and settlements (Phase 2)

### Recurring transactions

- [ ] Recurring rule CRUD with RRULE
- [ ] Worker materializes due transactions idempotently
- [ ] Catch-up policy and cap
- [ ] Upcoming transactions preview
- [ ] Recurring splits (Phase 2)

### Budgets

- [ ] Budget CRUD per category and period
- [ ] Spent vs limit, including child categories
- [ ] In-app budget alerts
- [ ] Rollover and custom period start (Phase 2)
- [ ] Email/push notifications (Phase 2)

### Multi-currency

- [ ] FX rate storage with source and manual override
- [ ] FX rate lookup with nearest-prior fallback
- [ ] Foreign-currency accounts with balances in their own currency
- [ ] `base_amount` and the rate used on every posting
- [ ] Base-currency reports and net worth
- [ ] FX impact shown as a report memo, not a ledger posting
- [ ] No revaluation or realized/unrealized FX P&L postings in v1
- [ ] Foreign-currency splits and settlements (Phase 2)
- [ ] Full FX accounting with clearing and revaluation (Phase 3, if ever needed)

### Credit cards

- [ ] Credit card account as a liability
- [ ] Payment as a transfer
- [ ] Outstanding balance
- [ ] Statement cycles, due dates, minimum payment (Phase 2)

## 4. Track B: portfolio

### Portfolio core

- [ ] Broker account CRUD
- [ ] Instrument CRUD with symbol, exchange, currency, ISIN/FIGI
- [ ] Provider symbol aliases
- [ ] Investment transactions: buy, sell, dividend, interest, fee, deposit, withdrawal, transfer
- [ ] Holdings derived from trades across all brokers
- [ ] Average cost basis, backed by a complete trade log so FIFO lots can be replayed later
- [ ] Ledger cash linkage and investment clearing account
- [ ] Manual price entry

### Market data

- [ ] `MarketDataProvider` interface
- [ ] One free adapter (Yahoo or Finnhub)
- [ ] Price cache and daily close job
- [ ] Manual price precedence
- [ ] Additional adapters (Phase 2)
- [ ] Benchmark prices (Phase 2)

### Performance and rebalancing

- [ ] Daily performance snapshots per broker and aggregate
- [ ] TWR
- [ ] XIRR
- [ ] Target allocation CRUD
- [ ] Rebalancing suggestions with drift threshold, cash buffer, and minimum trade
- [ ] Risk analysis and benchmark comparison (Phase 2)
- [ ] FIFO lots and tax reports (Phase 2, or MVP if tax reporting is a real goal)

### Reporting

- [ ] Dashboard: net worth, recent transactions, receivables
- [ ] Expense by category
- [ ] Income vs expense
- [ ] Cashflow over time
- [ ] Net worth trend
- [ ] Portfolio allocation
- [ ] Portfolio performance
- [ ] Export report data (CSV/JSON)

## 5. Client

- [ ] Flutter project scaffold with bundle id, flavors, and CI
- [ ] Riverpod, go_router, dio, `flutter_secure_storage`, Drift
- [ ] Generated Dart client from OpenAPI
- [ ] First-run server URL setup for self-hosting
- [ ] i18n setup, English strings, locale selection; `zh-Hans` additive
- [ ] Light/dark theme from design tokens
- [ ] Auth screens, first-run setup, session restore
- [ ] Ledger switcher
- [ ] Accounts, categories, transactions, splits
- [ ] Portfolio and reports
- [ ] Offline read cache and append-only outbox for new transactions and splits
- [ ] Offline edits, voids, and settlements (Phase 3)
- [ ] Flutter web/desktop builds (decided later)
- [ ] Biometric app lock (Phase 2)

## 6. Infrastructure

- [ ] Docker Compose dev and prod variants
- [ ] Migrations run on deploy
- [ ] Health and readiness endpoints
- [ ] Structured logs and request ids
- [ ] GitHub Actions: backend lint/type/test, client analyze/test, Docker build
- [ ] Dependency audit (`pip-audit`, `uv audit`)
- [ ] Backups and restore drill
- [ ] Seed/demo data script
- [ ] Caddy TLS configuration with a real domain
- [ ] Metrics and tracing (optional, later)

## 7. Phase 2 and later

Phase 2:

- Bill/receipt images (local volume or MinIO), attachment upload from mobile
- CSV/OFX import
- Rules and auto-categorization
- Payee autocomplete and quick-entry templates
- Piggy banks and savings goals
- Loan/mortgage tracking
- Credit card statement cycles
- FIFO lots, realized P&L, tax reports
- Watchlists, dividend projections, benchmark comparison, risk analysis
- 2FA, OIDC/SSO, API keys, session management
- Email/push notifications
- Calendar view
- Full-text and pinyin search
- Recurring splits
- Shared/household ledgers (schema is ready in v1; UI and invitations later)
- Flutter web and desktop builds (decided after mobile)

Phase 3 or not planned:

- Offline edits, voids, and settlements (requires a real sync and conflict design)
- Bank API connections (Plaid, Nordigen)
- Broker API connections (Alpaca, Interactive Brokers)
- Automatic trade execution
- Custom query language
- Plugin system
- Webhooks
- Accounting software export (QuickBooks, Xero)
- Tax filing
- Kubernetes deployment

## 8. Differentiators

1. One double-entry ledger for expenses, receivables, cash, and investments.
2. Group splitting where only your share is an expense and settlements never become income.
3. Multi-broker portfolio with TWR/XIRR and rebalancing suggestions.
4. Self-hosted, API-first, i18n-ready, with a real export path.
