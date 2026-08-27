# Vepna development stack

The development stack is intentionally local-only and uses disposable
credentials. It starts PostgreSQL 16, Redis 7, the Alembic migration job, the
FastAPI API and the Next.js web image:

```bash
docker compose -f infra/compose/dev.yml up --build
```

The first run creates named volumes and applies all migrations before the API
starts. Seed realistic users and learning data after the stack is healthy:

```bash
docker compose -f infra/compose/dev.yml run --rm \
  -e VEPNA_ENVIRONMENT=dev \
  -e MIGRATE_DATABASE_URL=postgresql+psycopg://vepna_migrate:vepna_migrate_dev@postgres:5432/vepna \
  migrate python scripts/seed_dev.py
```

The stack is not a production deployment. Replace every password, add TLS,
secret management, backups and restricted network exposure before operating a
shared environment. If Docker is unavailable, run the web checks locally and
run the API against an externally managed PostgreSQL/Redis instance.

The seed creates these local-only accounts (all use the password supplied via
`VEPNA_DEV_SEED_PASSWORD`): `admin@school-a.local`,
`teacher@school-a.local`, `student1@school-a.local` and
`student2@school-a.local`. The login form uses organization slug `school-a`.
