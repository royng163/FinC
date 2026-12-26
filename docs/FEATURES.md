# Features and Scope

FinC is a self-hosted personal finance app covering expense tracking, group bill splitting, and
multi-broker portfolio management. It is API-first, localized, and built on a double-entry ledger.

## 1. Scope

Expense tracking and portfolio management share one private per-user asset pool. Books partition
transactions, categories, budgets, and reports, and shared books let members collaborate without
sharing accounts or balances. The app runs as a single-user self-host on a multi-user schema with
account ownership and `book_members` roles enforced on every query. Offline writes are append-only
creates of transactions and splits.

## 2. Foundation

- **i18n/l10n:** English and `zh-Hans` through ARB and `gen_l10n`, locale-aware dates, numbers, and
  currency, with no hardcoded strings. The backend returns error codes, not localized prose.
- **Timezone and dates:** IANA timezone in settings; transaction `date` is a local `DATE`;
  timestamps are UTC.
- **Money contract:** `Decimal`/`NUMERIC(38,18)`, money as JSON strings, per-currency and
  per-asset decimals, crypto precision, largest-remainder splits, one rounding mode.
- **Idempotency:** client-generated UUIDs for transactions and accounts; retries cannot double-post.
- **Offline create queue:** Drift local store and an append-only outbox for new transactions and
  splits.
- **Book and asset scope:** private accounts belong to one user; book-scoped rows require membership;
  authorization tests deny cross-user private asset access and cross-book category postings.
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
- User settings: locale, timezone, base currency, theme, fiscal year
- Admin user management and password reset via CLI
- Rate limiting on login and registration
- Delete account with export-first confirmation
- 2FA

### Books and ledger core

- Private account CRUD: asset, liability, equity, with currency or crypto asset code
- Book CRUD, archive, and base currency
- Shared books: invite members with owner, editor, or viewer roles; members contribute using their
  own private accounts without seeing other members' balances
- Book category CRUD: income and expense categories, hierarchical with `parent_id`
- Transaction and posting creation with the zero-sum invariant
- Balance calculation per account
- Net worth in the user's base currency
- Transfers between private accounts across all books
- Tags scoped to a book
- Void/reversal flow; creator-only transaction changes in shared books
- Refunds linked to the original transaction, with full cancellation as a reversal
- Book switcher and book settings
- Default chart of categories for new books, with stable category keys

### Expense UX

- Transaction list with date, account, category, tag, and type filters
- Cursor pagination
- Transaction detail
- Add/edit transaction with calculator input and locale-aware amount parsing
- Transaction flag to exclude a transaction from spending, income, budget, cashflow, and rebate
  reports
- Book category management
- Tag management
- Quick entry and payee autocomplete

### Group splits

- Book-scoped contacts
- Split groups and members
- Split entry: equal, custom, percentage
- Receivable tracking per contact using the payer's private accounts
- Partial settlement and settlement allocation
- Write-off flow
- Receivables dashboard
- Multi-currency and crypto splits and settlements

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

### Multi-currency and crypto

- Currency metadata table with fiat and crypto assets and native decimal precision
- FX rate storage with source and manual override
- FX rate lookup with nearest-prior fallback
- Foreign-currency and crypto accounts with balances in their own currency or crypto units
- `base_amount` in the book base currency and the rate used on every posting
- Book reports in the book base currency; private net worth in the user base currency
- FX impact shown as a report memo, not a ledger posting
- Multi-currency and crypto splits and settlements

### Account billing

- Billing profile for accounts with statement cycles: statement closing day, due day rule, payment
  formula, and holiday calendar
- Statement month as the account billing cycle, showing period dates, closing date, due date,
  statement balance, payments made before the due date, remaining due, current balance, and
  statement spending
- Due day configured as a fixed day of month or a number of days after closing; due dates on
  weekends or public holidays roll to the next business day
- Statements computed from postings on demand

### Credit cards

- Credit card account as a liability, including fiat, stablecoin, and crypto-denominated cards
- Card belongs to one user; only the owner can post to or view the card, statements, rules, and
  estimates
- Card profile with credit limit and available credit
- Payment as a transfer
- Rebate rules per card and book expense category, including categories across books the card owner
  can access
- A transaction split across multiple expense categories attributes the full card posting to one
  dominant category, chosen by highest applicable rebate rate, then largest spend share on a tie
- Rebate percentage, effective dates, cap per accrual period, and minimum spend per transaction or
  per rule accrual period
- Zero-percent rules override a parent rule to opt a category out of rebate; transactions that
  should not earn rebate use a category with no rule or a 0% rule
- Parent category rebate rules cover descendant categories; the most specific matching rule wins
- A parent rule's minimum period spend includes eligible spend from descendant categories,
  including spend resolved to a more specific child rule
- Each rule's cap applies only to rebate estimated by that rule
- Rebate rules use either the statement cycle or calendar month as their accrual period
- A transaction with any linked refund or reversal is excluded from rebate estimates; refund and
  reversal transactions are not eligible spend
- Rebate estimates computed from postings and rules, with category and transaction breakdown; actual
  rebates recorded as normal card transactions

## 4. Portfolio

### Portfolio core

- Broker account CRUD for the user's private asset pool
- Instrument CRUD with symbol, exchange, currency, ISIN/FIGI
- Provider symbol aliases
- Investment transactions: buy, sell, dividend, interest, fee, deposit, withdrawal, transfer
- Holdings derived from trades across all of the user's brokers
- Average cost basis, backed by a complete trade log
- Private account cash linkage and investment clearing account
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
- Book switcher and shared-book membership management
- Private accounts, book categories, transactions, splits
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
- Shared books and collaborator roles
- Household and travel books without sharing private accounts

## 8. Differentiators

1. One private double-entry asset pool shared across books for expenses, receivables, cash, crypto,
   and investments.
2. Group splitting where only your share is an expense and settlements never become income.
3. Collaborative shared books that keep each member's accounts and balances private.
4. Multi-broker portfolio with TWR/XIRR and rebalancing suggestions.
5. Self-hosted, API-first, i18n-ready, with a real export path.
