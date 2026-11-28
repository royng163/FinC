# Deploy

Repo-wide rules live in the root `AGENTS.md`; this file covers `deploy/` only.

- `docker-compose.yml`: runs `api`, `db`, and `proxy` (Caddy). Redis and the ARQ worker are separate
  services.
- `Caddyfile`: reverse proxy to `api:8000`.
- `.env.example`: example environment values. Secrets come from the environment, not the Compose
  file.

Migrations run separately with `uv run alembic upgrade head` from `backend/`.
