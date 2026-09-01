# Vepna development stack

The development stack is intentionally local-only. Copy `.env.example` to
the ignored `.env` file and replace all database password placeholders before
starting it. PostgreSQL uses an entrypoint-only bootstrap account, a separate
`vepna_migrate` owner with `BYPASSRLS`, and the runtime `vepna_app` account with
`NOBYPASSRLS`; never pass the first two credentials to the API. The stack
starts PostgreSQL 16, Redis 7, the Alembic migration
job, the FastAPI API and the Next.js web image:

```bash
docker compose --env-file .env -f infra/compose/dev.yml up --build
```

The first run creates named volumes and applies all migrations before the API
starts. Seed realistic users and learning data after the stack is healthy:

```bash
export VEPNA_DEV_SEED_PASSWORD='choose-a-local-password-with-12-or-more-characters'
docker compose --env-file .env -f infra/compose/dev.yml run --rm \
  -e VEPNA_ENVIRONMENT=dev \
  -e VEPNA_DEV_SEED_PASSWORD \
  migrate python scripts/seed_dev.py
```

The stack is not a production deployment. Replace every password, add TLS,
secret management, backups and restricted network exposure before operating a
shared environment. If Docker is unavailable, run the web checks locally and
run the API against an externally managed PostgreSQL/Redis instance.

AI is intentionally disabled in the base stack. `compose/ai.yml` adds a private
Ollama service with no published host port. Add `compose/ai.nvidia.yml` only on
a host with a working NVIDIA container runtime, or `compose/ai.amd.yml` on a
supported Linux ROCm host. `compose/ai-server.example.yml` is a future private
AI-host example and requires an explicit bind address to avoid accidental public
exposure. Operational details are in `docs/AI-AND-RAG.md`.

The seed creates these local-only fictional accounts (all use the password
supplied via `VEPNA_DEV_SEED_PASSWORD`): `admin@demo.vepna.local`,
`teacher@demo.vepna.local`, `student@demo.vepna.local`,
`student2@demo.vepna.local` and `student3@demo.vepna.local`. The login form
uses organization slug `vepna-demo`. Re-running the seed updates the explicit
password and stable records without duplicating them.
