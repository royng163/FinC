# FinC — Feature Requirements

Comprehensive feature list comparing FinC with similar apps (Firefly III, Ghostfolio, Beancount, Qianjiapp).

---

## 1. Features We've Defined (in SYSTEM_DESIGN.md)

### Core Expense Tracking
- [x] Double-entry ledger (postings sum to zero)
- [x] Accounts (asset, liability, income, expense, equity)
- [x] Hierarchical categories (parent_id for tree)
- [x] Tags (many-to-many with transactions)
- [x] Transfers between accounts (two postings, no P&L)
- [x] Multi-currency with FX gain/loss tracking
- [x] Budgets per category/period (monthly/yearly)
- [x] Recurring transactions (iCalendar RRULE)
- [x] Group bill splitting (receivable tracking)
- [x] Split groups (recurring participants)

### Portfolio Management
- [x] Multiple broker accounts
- [x] Instrument tracking (stocks, ETFs, crypto, bonds, real estate, commodities)
- [x] Investment transactions (buy, sell, dividend, interest, fee, deposit, withdrawal)
- [x] Holdings derived from trades (average cost basis)
- [x] Portfolio spans multiple brokers
- [x] Time-weighted return (TWR)
- [x] Money-weighted return (XIRR)
- [x] Rebalancing suggestions (target allocation vs current)
- [x] Pluggable market data (Yahoo, Finnhub, Alpha Vantage)
- [x] Manual price entry fallback

### Infrastructure
- [x] Multi-user with JWT auth
- [x] Multiple ledgers per user
- [x] Self-hosted (Docker Compose)
- [x] API-first (OpenAPI -> generated Dart client)
- [x] Background jobs (ARQ: recurring, prices, snapshots)

---

## 2. Features Similar Apps Support (That We Haven't Defined)

### From Firefly III (23.7k stars)
- [ ] **Piggy banks** — savings goals (save toward a target amount)
- [ ] **Rules** — auto-categorization based on conditions (e.g., "if description contains 'Uber', categorize as Transport")
- [ ] **Credit card management** — payment cycles, due dates
- [ ] **Liability tracking** — loans, mortgages with interest calculation
- [ ] **CSV/OFX import** — import from bank statements
- [ ] **Export** — CSV, QIF, XML export
- [ ] **2FA authentication** — TOTP-based two-factor auth
- [ ] **Webhooks** — notify external services on transactions
- [ ] **Multi-language support** — i18n
- [ ] **Bill images** — attach receipts/photos to transactions
- [ ] **Autocomplete** — payee suggestions from history
- [ ] **Quick entry** — template-based fast transaction entry

### From Ghostfolio (8.7k stars)
- [ ] **Watchlists** — track instruments without owning them
- [ ] **Dividend tracking** — dividend history and projections
- [ ] **Asset allocation charts** — visual breakdown by class/region/sector
- [ ] **Risk analysis** — concentration risk, diversification score
- [ ] **Benchmark comparison** — compare portfolio vs index (S&P 500, etc.)
- [ ] **Export** — portfolio data export
- [ ] **Dark mode** — UI theme toggle

### From Beancount (5.7k stars)
- [ ] **Query language** — custom queries over transactions
- [ ] **Plugin system** — extend with custom logic
- [ ] **FIFO lot tracking** — tax-lot accounting
- [ ] **Price database** — historical prices with source tracking

### From Qianjiapp
- [ ] **Bill images** — receipt photos
- [ ] **Reimbursement tracking** — mark transactions as reimbursable
- [ ] **Calendar view** — transactions by date
- [ ] **Custom start day** — monthly budget start date
- [ ] **Pinyin search** — Chinese character search
- [ ] **Data export** — CSV, Excel export

---

## 3. Final Feature List (Prioritized)

### MVP (Must Have for Launch)

#### Auth & User Management
- [ ] User registration (email + password)
- [ ] Login (JWT access + refresh tokens)
- [ ] Password hashing (argon2)
- [ ] User settings (base currency, theme)
- [ ] Multi-user support

#### Ledger Core
- [ ] Account CRUD (asset, liability, income, expense, equity)
- [ ] Category tree (hierarchical income/expense)
- [ ] Transaction + posting creation (zero-sum invariant)
- [ ] Balance calculation per account
- [ ] Net worth calculation
- [ ] Transfers between accounts
- [ ] Tags (CRUD + association)
- [ ] Budgets (CRUD + spent-vs-limit)

#### Credit Card Management
- [ ] Credit card account type
- [ ] Payment cycle tracking (due date, payment date)
- [ ] Outstanding balance
- [ ] Minimum payment tracking

#### Expense UX
- [ ] Transaction list with filters (date, category, account, type)
- [ ] Transaction detail view
- [ ] Add/edit transaction with calculator input
- [ ] Category management (add, edit, delete, reorder)
- [ ] Tag management
- [ ] Budget view with progress

#### Group Splits
- [ ] Split bill entry (equal, custom, percentage)
- [ ] Split groups (recurring participants)
- [ ] Receivable tracking per person
- [ ] Settlement flow (mark settled, record transfer)

#### Recurring Transactions
- [ ] Recurring rule CRUD (RRULE support)
- [ ] Worker materializes due transactions daily
- [ ] Preview of upcoming transactions

#### Multi-Currency
- [ ] FX rate storage
- [ ] Cross-currency transactions
- [ ] FX gain/loss tracking

#### Portfolio Core
- [ ] Broker account CRUD
- [ ] Instrument CRUD (stock, ETF, crypto, etc.)
- [ ] Investment transaction recording
- [ ] Holdings derived from trades
- [ ] Cost basis calculation (average cost)
- [ ] Ledger cash linkage (deposits/withdrawals mirror)

#### Market Data
- [ ] MarketDataProvider interface
- [ ] Yahoo Finance adapter
- [ ] Redis quote cache
- [ ] Manual price entry
- [ ] Daily price fetch job

#### Performance & Rebalancing
- [ ] Performance snapshots (daily)
- [ ] TWR calculation
- [ ] XIRR calculation
- [ ] Target allocation CRUD
- [ ] Rebalancing suggestions

#### Reporting
- [ ] Dashboard (net worth, recent transactions, receivables)
- [ ] Expense by category (pie chart)
- [ ] Income vs expense (bar chart)
- [ ] Cashflow over time (line chart)
- [ ] Net worth trend (line chart)
- [ ] Portfolio allocation (pie chart)
- [ ] Portfolio performance (line chart)

#### Infrastructure
- [ ] Docker Compose (api, worker, db, redis, proxy)
- [ ] Alembic migrations
- [ ] GitHub Actions CI (lint, type-check, test)
- [ ] Health endpoint
- [ ] Structured logging

---

### Phase 2 (After MVP Launch)

#### Enhanced Expense Tracking
- [ ] Bill/receipt image storage (MinIO)
- [ ] Reimbursement tracking
- [ ] Credit card payment cycles
- [ ] Liability tracking (loans, mortgages)
- [ ] Piggy banks (savings goals)
- [ ] Transaction rules (auto-categorization)
- [ ] Quick entry templates
- [ ] Payee autocomplete

#### Enhanced Portfolio
- [ ] FIFO lot tracking (tax-lot accounting)
- [ ] Watchlists (track without owning)
- [ ] Dividend tracking & projections
- [ ] Benchmark comparison (vs S&P 500, etc.)
- [ ] Risk analysis (concentration, diversification)
- [ ] Additional market data adapters (Finnhub, Alpha Vantage)

#### Import/Export
- [ ] CSV import (bank statements)
- [ ] OFX import
- [ ] CSV/QIF export
- [ ] Portfolio data export

#### Auth Enhancements
- [ ] 2FA (TOTP)
- [ ] OIDC/SSO (Google, Apple)
- [ ] API key authentication
- [ ] Session management

#### UI/UX
- [ ] Dark mode
- [ ] Calendar view
- [ ] Search (full-text)
- [ ] Custom start day for monthly budgets
- [ ] Multi-language support (i18n)

---

### Phase 3 (Future Enhancements)

#### Advanced Features
- [ ] Shared/household ledgers
- [ ] Recurring splits
- [ ] Webhooks (notify external services)
- [ ] Custom query language
- [ ] Plugin system
- [ ] Tax report generation

#### Platform Expansion
- [ ] Flutter web build
- [ ] Flutter desktop builds (macOS, Windows, Linux)
- [ ] Progressive Web App (PWA)

#### Integrations
- [ ] Bank API connections (Plaid, Nordigen)
- [ ] Broker API connections (Alpaca, Interactive Brokers)
- [ ] Accounting software export (QuickBooks, Xero)

---

## 4. Feature Comparison Matrix

| Feature | FinC (MVP) | Firefly III | Ghostfolio | Beancount |
|---------|------------|-------------|------------|-----------|
| **Expense Tracking** | Yes | Yes | No | Yes |
| **Portfolio Tracking** | Yes | No | Yes | Yes |
| **Double-Entry** | Yes | Yes | No | Yes |
| **Bill Splitting** | Yes | No | No | No |
| **Multi-Currency** | Yes | Yes | Yes | Yes |
| **Recurring** | Yes | Yes | No | Yes |
| **Budgets** | Phase 2 | Yes | No | No |
| **Tags** | Yes | Yes | No | No |
| **TWR/XIRR** | Yes | No | Yes (ROAI) | No |
| **Rebalancing** | Yes | No | No | No |
| **Mobile App** | Yes (Flutter) | No (Web only) | PWA | No |
| **Self-Hosted** | Yes | Yes | Yes | Yes |
| **API-First** | Yes | Yes | Yes | No |
| **Bill Images** | Phase 2 | Yes | No | No |
| **Credit Cards** | Yes | Yes | No | No |
| **Rules/Auto** | Phase 2 | Yes | No | No |
| **Import/Export** | Phase 2 | Yes | Yes | Yes |
| **2FA** | Phase 2 | Yes | No | No |

---

## 5. Unique Selling Points (FinC vs Others)

1. **Only app combining expense tracking + portfolio + bill splitting**
2. **Mobile-first** (Flutter native app, not just web)
3. **Double-entry ledger** (accounting-grade accuracy)
4. **Portfolio spans multiple brokers** (unified view)
5. **Group bill splitting** (expense = my share only, not inflated)
6. **Self-hosted** (data stays on your server)
7. **API-first** (contract-first with OpenAPI)

