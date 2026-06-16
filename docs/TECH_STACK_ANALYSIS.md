# Tech Stack Analysis (Final)

Decision record for a self-hosted personal finance app (expense tracking + portfolio management). Goals: demonstrate industry-standard engineering, mobile-first with expansion to web/desktop, self-hostable, flexible and extensible.

## Constraints driving the choices
- **Mobile-first**, but architecture must expand to web and desktop later -> API-first backend, client framework that can target multiple platforms.
- **Finance domain math**: portfolio performance (time-weighted return, money-weighted XIRR), cost basis, rebalancing optimization.
- **Self-host**: small operational footprint, Docker, no mandatory paid services.
- **Solo build**: fast iteration, strong ecosystem, low ceremony.
- **Shared ledgers**: two users sharing the same ledger (household, business partners).
- **Multiple ledgers**: per-user ledger switching (Personal, Business, Household).
- **Recurring transactions**: iCalendar RRULE support.
- **Multi-currency**: cross-currency transactions with FX gain/loss tracking.

---

## Decision 1 — Backend / API

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **FastAPI (Python)** | Best finance-math ecosystem (`numpy`/`scipy`/`pandas` for XIRR, TWR, rebalancing); async; auto-generated OpenAPI -> typed clients; fast to build | Dynamic typing (mitigated by Pydantic + mypy) | **Chosen** |
| NestJS (TypeScript) | One language if client also TS; marketable; strong structure | Type-sharing edge is lost because client = Flutter (Dart); financial math libs weaker in JS | Rejected |
| Spring Boot (Java) | Enterprise standard; strong static typing | Heavy, verbose, slow to build solo; overkill for scope | Rejected |
| Go (chi/Echo) | Leanest binary; fast; great self-host footprint | Hand-written financial math; smaller data/finance library set | Rejected |

**Rationale**: The deciding factor is the portfolio domain. Performance and rebalancing need solid numeric tooling, which Python has natively (`scipy.optimize` for IRR, `numpy` for allocation math). FastAPI's auto OpenAPI spec replaces the type-sharing benefit that would have favored NestJS — it generates a typed Dart client for Flutter. Result: clean async REST API, strong validation (Pydantic v2), fast iteration.

**Backend stack**: FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async) + Alembic + PostgreSQL + Redis + ARQ (task queue). Auth via OAuth2 password flow, JWT access/refresh, argon2 hashing. Tooling: ruff, mypy, pytest + testcontainers.

---

## Decision 2 — Client framework

| Option | Mobile | Web | Desktop | Verdict |
|---|---|---|---|---|
| **Flutter** | Native iOS/Android | `flutter build web` | macOS/Win/Linux | **Chosen** |
| React Native + Expo | Native iOS/Android | OK via react-native-web | Weak (needs RN-Windows/macOS) | Rejected |
| Two codebases (mobile + React web) | Best per-platform | Best | Separate again | Rejected |

**Rationale**: The requirement is "mobile now, expandable to web and desktop later." Flutter is the only single-codebase option that compiles to all four targets without rework. Strong offline support (drift/SQLite), full UI control. Since the backend is Python, there is no TS-sharing reason to prefer React Native. Two codebases maximize per-platform quality but multiply effort — not justified for a solo demo.

**Client stack**: Flutter + Riverpod (state) + go_router (nav) + dio + openapi-generator (Dart client from backend OpenAPI) + drift (offline cache) + freezed (models).

---

## Decision 3 — User scope / tenancy

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Multi-user** | Demonstrates auth/authz + data isolation; industry-standard; future-proof | Slightly more upfront work | **Chosen** |
| Single user | Simpler auth | Weak as a skills demo; painful to retrofit multi-user | Rejected |

**Rationale**: Per-user isolation is cheap if designed in from day 1 (every row carries `user_id`, all queries scoped, JWT identity). Retrofitting it later is expensive and error-prone. Multi-user also showcases authentication/authorization skill, which matters for a portfolio piece. Schema leaves room for shared/household ledgers via `ledger_access` table.

---

## Decision 4 — Accounting model

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Double-entry ledger** | Mathematically correct by construction; industry standard (GnuCash, Beancount, QuickBooks); audit trail; handles splits/transfers/cross-currency naturally | Steeper learning curve; more tables | **Chosen** |
| Single-entry with effectiveAmount | Simpler mental model; less boilerplate | Error-prone; splits require special cases; hard to audit; no FX gain/loss tracking | Rejected |

**Rationale**: Double-entry is THE industry standard for accounting software. Every transaction balances to zero by construction. Splits, transfers, reimbursements, and cross-currency transactions are handled naturally — no special cases or derived fields. The $300 dinner example: Bank -300, Food +100, Receivable +200 sums to 0. Repayment: Bank +80, Receivable -80. Mathematically proven, not just "should work if the code is right."

**Money handling**: All monetary values `NUMERIC` mapped to Python `Decimal` — never float. This prevents rounding errors that accumulate in financial calculations.

---

## Decision 5 — State management (Flutter)

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Riverpod** | Modern; less boilerplate; excellent testability; compile-safe | Newer, less enterprise adoption than BLoC | **Chosen** |
| BLoC | Enterprise adoption; explicit events/states; great for complex state | More boilerplate; steeper learning curve | Alternative |
| GetX | Lowest boilerplate; easy to learn | Mixes UI/logic/state; hard to test; low enterprise adoption | Rejected |
| Provider | Simple; Google-supported | Doesn't separate business logic; limited for complex state | Rejected |

**Rationale**: Riverpod is more modern and productive than BLoC, with excellent testability. Since the backend handles business logic (double-entry calculations, portfolio math), the Flutter state management primarily manages UI state and API calls — Riverpod is sufficient. BLoC would be equally valid but more verbose.

---

## Decision 6 — Offline cache (Flutter)

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Drift (SQLite)** | Full SQL queries; type-safe; complex filtering/sorting/joins offline | More setup than key-value stores | **Chosen** |
| Hive | Fastest key-value; simple | No complex queries; no joins | Rejected |
| Isar | Fast; good queries | Newer; less mature | Rejected |

**Rationale**: For a finance app, offline queries matter — filtering transactions by date range, sorting by amount, joining with categories. Drift (SQLite) supports full SQL offline, which Hive cannot. Drift also has excellent type safety and code generation.

---

## Decision 7 — Market data source

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Free API + manual fallback** | No cost; pluggable provider adapter; manual override always available | Free tiers have rate limits | **Chosen** |
| Manual entry only | No external dependency | Tedious; poor valuation/performance UX | Rejected |
| Paid provider | Best data quality | Ongoing cost; unnecessary for personal use | Rejected (adapter still supports it) |

**Rationale**: A `MarketDataProvider` interface (Strategy pattern) decouples the core from any vendor. Free tiers (yfinance / Finnhub / Alpha Vantage) cover personal use; Redis caches quotes; a daily job stores closing prices. Manual price entry is always available for untracked instruments or as fallback. Swapping to a paid feed later is a config change, not a rewrite.

---

## Decision 8 — Infrastructure

| Option | Pros | Cons | Verdict |
|---|---|---|---|
| **Docker Compose (5 services)** | Simple; one `docker compose up`; self-hostable | Limited scaling | **Chosen** |
| Docker Compose (7+ services) | More features (Keycloak, MinIO, RabbitMQ) | Over-engineered for solo project; more maintenance | Rejected |
| Kubernetes (k3s) | Production-grade orchestration | Overkill for personal project | Deferred |

**Rationale**: For a solo project, 5 services is enough: `api`, `worker`, `db` (postgres), `redis`, `proxy` (Caddy). Keycloak is overkill — JWT + argon2 is sufficient. MinIO can be added later if receipt images are needed. ARQ (Redis-based) is simpler than RabbitMQ — one fewer service.

**Final services**:
- `api` — FastAPI application
- `worker` — ARQ background jobs (recurring transactions, price fetch, performance snapshots)
- `db` — PostgreSQL + TimescaleDB
- `redis` — Cache + ARQ broker
- `proxy` — Caddy (auto-TLS)
- `web` (optional) — Flutter web build

---

## Final stack

```
Backend : FastAPI + Pydantic v2 + SQLAlchemy 2.0 (async) + Alembic
DB      : PostgreSQL (NUMERIC/Decimal money, never float)
Cache/Q : Redis + ARQ (recurring txns, quote fetch, perf snapshots)
Auth    : OAuth2 password flow, JWT (access+refresh), argon2
Math    : numpy / scipy (XIRR, TWR, rebalancing)
Client  : Flutter (iOS/Android now; web + desktop later) + Riverpod + drift
Contract: OpenAPI -> generated Dart client
Infra   : Docker Compose (api, worker, db, redis, Caddy proxy) + GitHub Actions CI
Observe : structlog JSON logs, Prometheus /metrics, optional OpenTelemetry
```

All components are industry-standard, free, and self-hostable. The architecture is API-first and modular, so new clients (web/desktop) and new bounded contexts attach without disturbing the core.

---

## Component comparison summary

| Component | Chosen | Runner-up | Why chosen |
|-----------|--------|-----------|------------|
| Backend | FastAPI (Python) | NestJS (TypeScript) | Finance math ecosystem (scipy/numpy) |
| Database | PostgreSQL | MySQL, MongoDB | ACID, JSONB, extensions, double-entry support |
| Cache/Queue | Redis + ARQ | RabbitMQ | Simpler (Redis-based), fewer services |
| Auth | JWT + argon2 | Keycloak | Simpler, sufficient for solo project |
| Flutter State | Riverpod | BLoC | Modern, less boilerplate, excellent testing |
| Flutter Offline | Drift (SQLite) | Hive | Full SQL queries offline |
| Reverse Proxy | Caddy | Nginx | Auto-TLS, simpler config |
| ORM | SQLAlchemy 2.0 | TypeORM | Mature, async, excellent documentation |
| Testing | pytest + testcontainers | Jest | Better fixture support, real Postgres in tests |
| Money Type | NUMERIC/Decimal | FLOAT | Prevents rounding errors in finance |
| Accounting | Double-entry ledger | Single-entry | Industry standard, mathematically correct |
