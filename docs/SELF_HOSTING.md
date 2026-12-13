# Self-Hosting

FinC runs as one Docker Compose stack. Caddy terminates TLS, the API serves `/api/v1`, PostgreSQL
holds the ledger, and Redis backs the cache, rate limits, and the SAQ job queue.

## Requirements

- Docker Engine with Compose v2.
- A domain whose DNS points at the host, so Caddy can issue a certificate.
- A backup target outside the host for database dumps.

## Services

| Service | Role |
| --- | --- |
| `proxy` | Caddy, TLS termination, reverse proxy to the API |
| `api` | FastAPI application |
| `worker` | SAQ worker: recurring transactions, prices, snapshots |
| `db` | PostgreSQL |
| `redis` | cache, rate limits, job queue |

Only the proxy publishes ports. `db` and `redis` stay on the internal network.

## Configuration

Settings come from the environment, never from the Compose file:

| Variable | Purpose |
| --- | --- |
| `DATABASE_URL` | PostgreSQL connection string |
| `JWT_SECRET_KEY` | signs access tokens; at least 32 characters |
| `CORS_ORIGINS` | comma-separated exact origins; never `*` with credentials |
| `ALLOW_REGISTRATION` | keep `false`; the first-run setup creates the admin |

## First run

1. Start the stack with `docker compose up -d`.
2. Apply migrations with `docker compose exec api alembic upgrade head`.
3. Open the site and complete setup. The first account becomes the admin and registration closes.
4. Confirm `GET /health` returns 200 and `GET /ready` reports the database reachable.

## Upgrades

1. Back up the database and named volumes.
2. Pull the new image tag.
3. Run `alembic upgrade head` before the API starts.
4. Restart the API and worker.
5. Smoke test login, the dashboard, and one transaction.

## Rollback

Restore the backup and run the previous image tag. The backup, not a downgrade migration, is the
rollback path.

## Backups

Take scheduled `pg_dump` backups and copy them off the host. Test the restore procedure on a clean
host; an untested backup is a guess.

## Operations

- `/health` is liveness; `/ready` checks the database.
- Logs are structured JSON with request ids. Tokens, passwords, account numbers, and raw financial
  payloads never reach them.
- Caddy handles certificates; no separate certificate cron is needed.
