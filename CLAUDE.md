# FinC Project Rules

## Project Overview
Self-hosted personal finance app: expense tracking (qianjiapp-style) + portfolio management.
Stack: FastAPI + PostgreSQL + Flutter + double-entry ledger.

## Architecture Reference
- Read `docs/SYSTEM_DESIGN.md` for full architecture
- Read `docs/TECH_STACK_ANALYSIS.md` for tech decisions
- Read `docs/SDLC.md` for development process

## Development Workflow
1. **Plan first**: Read SYSTEM_DESIGN.md, understand the feature, write task plan
2. **Build focused**: Work on one module at a time (backend OR client, not both)
3. **Test always**: Every feature needs tests before marking done
4. **Commit atomic**: One logical change per commit, conventional format

## Critical Rules (NEVER violate)
- **Double-entry**: Every transaction creates postings that sum to zero
- **Decimal for money**: NEVER use float. Always `Decimal("100.50")`
- **Multi-tenancy**: ALL queries must filter by `user_id`
- **Portfolio spans brokers**: Aggregations query across ALL broker accounts

## Code Style
- Backend: ruff (lint+format), mypy (type-check), pytest (test)
- Frontend: flutter analyze, flutter test
- Commits: `feat(scope): description`, `fix(scope): description`, etc.

## File Structure
```
backend/app/     # FastAPI modules (auth, ledger, splits, portfolio, marketdata)
client/lib/      # Flutter features (auth, ledger, splits, portfolio, reporting)
deploy/          # docker-compose.yml, Caddyfile
docs/            # SYSTEM_DESIGN.md, TECH_STACK_ANALYSIS.md, SDLC.md
```

## Testing Requirements
- Use testcontainers for real PostgreSQL (not mocks)
- Test zero-sum invariant for every posting creation
- Test split correctness: expense = my share only
- Test portfolio: TWR and XIRR against known answers

## API Conventions
- Base: `/api/v1/`
- Auth: Bearer JWT
- Response: `{ "data": [...], "meta": { "total": 100 } }`
- Errors: `{ "detail": "Error message" }`
