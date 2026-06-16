# AGENTS.md — FinC Development Guide for Code Agents

## Project Overview

FinC is a self-hosted personal finance app with two domains:
1. **Expense tracking** (qianjiapp-style) with group bill splitting
2. **Portfolio management** across multiple broker accounts

Stack: FastAPI + PostgreSQL + Flutter + double-entry ledger

## Repository Structure (Final)

```
finC/
├── backend/                    # FastAPI backend
│   ├── app/
│   │   ├── core/              # Config, security, DB session, dependencies
│   │   ├── auth/              # Authentication module
│   │   ├── ledger/            # Core double-entry accounting
│   │   ├── splits/            # Group bill splitting
│   │   ├── portfolio/         # Investment tracking (spans multiple brokers)
│   │   ├── marketdata/        # Pluggable price feeds
│   │   ├── reporting/         # Aggregate report endpoints
│   │   ├── worker/            # ARQ background tasks
│   │   └── main.py
│   ├── alembic/               # Database migrations
│   ├── tests/                 # pytest + testcontainers
│   ├── pyproject.toml
│   └── Dockerfile
├── client/                    # Flutter app
│   ├── lib/features/{auth,ledger,splits,portfolio,reporting,settings}
│   ├── lib/generated/         # Generated Dart client from OpenAPI
│   └── pubspec.yaml
├── deploy/
│   ├── docker-compose.yml     # api, worker, db, redis, proxy
│   └── .env.example
└── docs/
    ├── SYSTEM_DESIGN.md
    ├── TECH_STACK_ANALYSIS.md
    └── AGENTS.md              # This file
```

## Key Rules for Code Agents

### 1. Double-Entry Ledger (CRITICAL)

Every financial transaction creates **postings** that sum to zero.

```python
# CORRECT
postings = [
    Posting(account_id=bank, amount=Decimal("-100"), currency="USD"),
    Posting(account_id=food, amount=Decimal("100"), currency="USD"),
]
# sum = 0 ✓

# WRONG
transaction.amount = 100  # NEVER DO THIS
```

### 2. Money Type: Decimal, NEVER Float

```python
amount: Decimal = Decimal("100.50")  # ✓
amount: float = 100.50                # ✗ causes rounding errors
```

### 3. Multi-Tenancy: Always Filter by user_id

```python
stmt = select(Account).where(Account.user_id == current_user.id)  # ✓
stmt = select(Account)  # ✗ exposes other users' data
```

### 4. Portfolio Spans Multiple Brokers

Holdings derived from trades across ALL broker accounts. Aggregation queries must span brokers:

```sql
SELECT instrument_id, SUM(quantity) as total_quantity
FROM holdings_view WHERE user_id = ?
GROUP BY instrument_id;
```

### 5. Split Bills: Use Postings, Not effectiveAmount

The double-entry model handles splits naturally. No special `effectiveAmount` field needed.

## Testing Requirements

- **Use testcontainers** for real PostgreSQL (not mocks)
- **Test zero-sum invariant** for every posting creation
- **Test split correctness**: expense = my share only, receivable tracks rest
- **Test portfolio**: TWR against hand-computed, XIRR against known-answer

## API Conventions

- Base: `/api/v1/`
- Auth: Bearer JWT
- Pagination: `?page=1&per_page=20`
- Response: `{ "data": [...], "meta": { "total": 100 } }`
- Errors: `{ "detail": "Error message" }`
