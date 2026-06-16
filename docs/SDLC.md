# FinC — SDLC & Development Process

## Overview

This document defines the software development lifecycle for FinC, designed for solo development with code agents (AI-assisted). The process balances industry-standard practices with practical speed.

---

## 1. Development Stages

### Stage 0: Foundation (Week 1)

**Goal**: Working skeleton with CI/CD, Docker, and auth.

| Task | Deliverable |
|------|-------------|
| Initialize monorepo | `backend/`, `client/`, `deploy/`, `docs/` |
| Docker Compose | `api`, `worker`, `db`, `redis`, `proxy` running |
| FastAPI skeleton | `/health` endpoint, OpenAPI auto-generated |
| SQLAlchemy + Alembic | Base models, first migration |
| JWT auth | Register, login, refresh endpoints |
| Flutter shell | Login screen, API client generated from OpenAPI |
| GitHub Actions CI | Lint (ruff), type-check (mypy), test (pytest) |
| AGENTS.md | Code agent context file |

**Exit criteria**: `docker compose up` runs all services. CI passes. Can register and login via API.

---

### Stage 1: Ledger Core (Weeks 2-3)

**Goal**: Double-entry accounting working end-to-end.

| Task | Deliverable |
|------|-------------|
| Account CRUD | Create/read/update accounts (asset, liability, income, expense, equity) |
| Category tree | Hierarchical income/expense categories via `parent_id` |
| Transaction + postings | Create transaction with 2+ postings, zero-sum invariant enforced |
| Balance calculation | Sum of postings per account |
| Net worth | Sum(asset balances) - sum(liability balances) |
| Transfers | Two-posting transaction between asset accounts |
| Tags | Tag CRUD, transaction-tag association |
| Budgets | Budget CRUD, spent-vs-limit query |
| Flutter screens | Account list, transaction list, add transaction |

**Exit criteria**: Can create accounts, log expenses, view balances, see net worth. All tests pass including zero-sum invariant.

---

### Stage 2: Expense UX (Week 4)

**Goal**: Full expense tracking matching qianjiapp features.

| Task | Deliverable |
|------|-------------|
| Recurring transactions | `recurring_rule` + RRULE, worker materializes daily |
| Multi-currency | `fx_rate` table, cross-currency postings with FX gain/loss |
| Reporting endpoints | Spend by category, income vs expense, cashflow, net-worth trend |
| Flutter screens | Category management, budget view, reports with charts |

**Exit criteria**: Can set up recurring transactions, log multi-currency expenses, view reports.

---

### Stage 3: Group Splits (Week 5)

**Goal**: Bill splitting that doesn't distort expense/income.

| Task | Deliverable |
|------|-------------|
| Split service | Creates postings + `split_detail` |
| Receivable tracking | Per-person balance from unsettled shares |
| Settlement flow | Mark settled, or record transfer + mark settled |
| Split groups | Recurring groups (Office Lunch Crew) |
| Flutter screens | Split entry, settle flow, receivables dashboard |

**Exit criteria**: Can record $300 dinner, my share $100, friends owe $200. Settlement reduces receivable, not income.

---

### Stage 4: Portfolio Core (Weeks 6-7)

**Goal**: Investment tracking across multiple brokers.

| Task | Deliverable |
|------|-------------|
| Broker account CRUD | Create/read broker accounts |
| Instrument CRUD | Create instruments (stock, ETF, crypto, etc.) |
| Investment transactions | Record buy/sell/dividend/deposit/withdrawal |
| Derived holdings | Calculate current positions from trades |
| Cost basis | Average cost default, FIFO later |
| Ledger cash linkage | Deposits/withdrawals mirror into ledger postings |
| Flutter screens | Broker list, instrument list, trade entry, holdings view |

**Exit criteria**: Can add broker, record trades, see holdings with cost basis.

---

### Stage 5: Market Data (Week 8)

**Goal**: Live prices and historical data.

| Task | Deliverable |
|------|-------------|
| MarketDataProvider interface | Strategy pattern for pluggable feeds |
| Yahoo adapter | yfinance-based quote and historical |
| Finnhub adapter | REST-based quote and historical |
| Redis cache | Cache quotes, TTL-based |
| Manual price entry | Fallback for untracked instruments |
| Daily price job | Worker fetches closing prices, writes `price` table |

**Exit criteria**: Can fetch live quotes, view price history, manual fallback works.

---

### Stage 6: Performance & Rebalancing (Week 9)

**Goal**: Portfolio analytics and rebalancing suggestions.

| Task | Deliverable |
|------|-------------|
| Performance snapshots | Daily job records market_value, cost_basis, net_cashflow |
| TWR calculation | Time-weighted return from snapshots |
| XIRR calculation | Money-weighted return via scipy.optimize |
| Rebalancing engine | Compare current vs target allocation, suggest trades |
| Flutter screens | Performance charts, allocation pie, rebalance view |

**Exit criteria**: Can view TWR/XIRR, see rebalancing suggestions with specific buy/sell amounts.

---

### Stage 7: Polish & Production (Week 10)

**Goal**: Production-ready, documented, deployable.

| Task | Deliverable |
|------|-------------|
| Error handling | Consistent error responses, logging |
| Rate limiting | API rate limiting |
| Seed/demo data | Sample data for testing |
| Documentation | API docs, user guide |
| App store prep | Screenshots, descriptions, privacy policy |
| Final testing | End-to-end manual test, all CI passing |

**Exit criteria**: Can `docker compose up` and use the full app. CI green. Ready for deployment.

---

## 2. Git Strategy

### Branch Model: Simplified Git Flow

```
main                    # Production-ready, always deployable
├── develop             # Integration branch, next release
│   ├── feature/xxx     # Feature branches
│   ├── fix/xxx         # Bug fix branches
│   └── refactor/xxx    # Refactor branches
```

### Rules

1. **`main`** is always stable. Never push directly. Only via PR from `develop`.
2. **`develop`** is the working branch. All feature branches merge here.
3. **Feature branches** are short-lived (1-3 days max). Name: `feature/short-description`.
4. **Commits** are atomic and descriptive. No "WIP" or "fix stuff".

### Commit Convention

```
<type>(<scope>): <description>

[optional body]

[optional footer]
```

**Types**:
- `feat`: New feature
- `fix`: Bug fix
- `refactor`: Code restructure (no behavior change)
- `test`: Adding/fixing tests
- `docs`: Documentation
- `chore`: Build, CI, config
- `style`: Formatting, no code change

**Examples**:
```
feat(ledger): add transaction creation with zero-sum invariant
fix(splits): correct receivable calculation for partial settlement
refactor(portfolio): extract holdings calculation to service
test(ledger): add invariant tests for cross-currency transactions
docs(api): add OpenAPI descriptions for split endpoints
```

### Workflow

```bash
# Start new feature
git checkout develop
git pull
git checkout -b feature/add-recurring-transactions

# Work on feature (multiple commits)
git add backend/app/ledger/recurring.py
git commit -m "feat(ledger): add recurring rule model"
git add backend/tests/test_recurring.py
git commit -m "test(ledger): add recurring rule tests"

# Push and create PR
git push -u origin feature/add-recurring-transactions
# Create PR: feature/add-recurring-transactions -> develop

# After review/CI passes, merge
# Delete feature branch

# Periodically: develop -> main (release)
```

### PR Requirements

- [ ] CI passes (lint, type-check, tests)
- [ ] No decrease in test coverage
- [ ] API docs updated (if endpoint changes)
- [ ] Database migration included (if schema changes)

---

## 3. Code Agent Development Strategy

### How to Work with Code Agents

Code agents (like MiMoCode, Cursor, Copilot) work best with clear, bounded tasks. Don't give them the entire app — give them a specific module with context.

### Task Batching

Break work into **atomic tasks** that can be completed in one session:

```
BAD:  "Build the entire ledger module"
GOOD: "Create the Account model with SQLAlchemy, including type enum 
       (asset, liability, income, expense, equity), and Alembic migration"
```

### Context Files

Provide code agents with:

1. **AGENTS.md** — Project rules, architecture, conventions
2. **Relevant model files** — Show existing models they need to follow
3. **Test examples** — Show testing patterns
4. **API conventions** — Response format, auth, pagination

### Task Template for Code Agents

```markdown
## Task: [Short description]

### Context
- Working on: [module name]
- Related files: [list files to read]
- Follow patterns from: [example file]

### Requirements
1. [Specific requirement 1]
2. [Specific requirement 2]
3. [Specific requirement 3]

### Constraints
- Use Decimal for money (never float)
- All queries must filter by user_id
- Follow existing code style in [file]

### Testing
- Add tests in [test file]
- Test zero-sum invariant
- Test error cases

### Definition of Done
- [ ] Code written
- [ ] Tests pass
- [ ] No lint errors
- [ ] Migration created (if schema change)
```

### Recommended Development Order

1. **Backend first** — Get API working before UI
2. **Models before routes** — Define data model, then endpoints
3. **Tests before features** — Write test first, then implement
4. **Core before UI** — Ledger core before Flutter screens

### Code Agent Session Management

Each code agent session should:
1. Read AGENTS.md and relevant context files
2. Understand the current task boundaries
3. Make focused changes (1-3 files typically)
4. Run tests to verify
5. Commit with descriptive message

### File Ownership

To avoid conflicts between agents:

| Area | Owner | Notes |
|------|-------|-------|
| `backend/app/core/` | Human | Config, security — rarely changes |
| `backend/app/ledger/` | Agent A | Double-entry core |
| `backend/app/splits/` | Agent B | Group bill splitting |
| `backend/app/portfolio/` | Agent C | Investment tracking |
| `backend/app/marketdata/` | Agent D | Price feeds |
| `client/lib/features/` | Agent E | Flutter screens |
| `deploy/` | Human | Infrastructure |

---

## 4. Quality Gates

### Pre-commit (Automated)

```yaml
# .pre-commit-config.yaml
repos:
  - repo: local
    hooks:
      - id: ruff
        name: ruff lint
        entry: ruff check
        language: system
      - id: ruff-format
        name: ruff format
        entry: ruff format --check
        language: system
      - id: mypy
        name: mypy
        entry: mypy backend/app
        language: system
```

### CI Pipeline (GitHub Actions)

```yaml
# .github/workflows/ci.yml
name: CI
on: [push, pull_request]
jobs:
  backend:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: postgres:16
        env:
          POSTGRES_DB: finc_test
          POSTGRES_USER: test
          POSTGRES_PASSWORD: test
        ports: ['5432:5432']
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.12'
      - run: pip install -e backend[dev]
      - run: ruff check backend/
      - run: mypy backend/app
      - run: cd backend && pytest --tb=short
  
  flutter:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: subosito/flutter-action@v2
      - run: cd client && flutter analyze
      - run: cd client && flutter test
```

### Manual Review Checklist

Before merging to `develop`:
- [ ] Feature works end-to-end
- [ ] No regressions in existing features
- [ ] Error handling is appropriate
- [ ] No sensitive data in logs
- [ ] Database migration is reversible

---

## 5. Release Process

### Versioning: Semantic Versioning

```
MAJOR.MINOR.PATCH
1.0.0 -> 1.0.1 (bug fix) -> 1.1.0 (new feature) -> 2.0.0 (breaking change)
```

### Release Steps

1. **Feature freeze on `develop`**
2. **QA**: Full manual test on `develop`
3. **Version bump**: Update version in `pyproject.toml` and `pubspec.yaml`
4. **Changelog**: Update `CHANGELOG.md`
5. **Merge `develop` -> `main`**: Create PR, wait for CI
6. **Tag**: `git tag v1.0.0`
7. **Deploy**: Build and push Docker images
8. **Announce**: Release notes

---

## 6. Emergency Hotfix Process

For critical bugs in production:

```bash
# Create hotfix from main
git checkout main
git pull
git checkout -b hotfix/fix-critical-bug

# Fix the bug
# ... commit fixes ...

# Merge to both main and develop
git checkout main
git merge hotfix/fix-critical-bug
git tag v1.0.1

git checkout develop
git merge hotfix/fix-critical-bug

# Delete hotfix branch
git branch -d hotfix/fix-critical-bug
```

---

## Summary

| Aspect | Choice |
|--------|--------|
| **SDLC** | Iterative, 10-week milestones |
| **Git** | Simplified Git Flow (main, develop, feature branches) |
| **Commits** | Conventional commits (feat, fix, refactor, test, docs) |
| **PRs** | Required for all changes, CI must pass |
| **Code Agents** | Atomic tasks with context files, clear boundaries |
| **Testing** | Testcontainers for real PostgreSQL, invariant tests |
| **CI** | GitHub Actions (lint, type-check, test) |
| **Releases** | Semantic versioning, tagged on main |
