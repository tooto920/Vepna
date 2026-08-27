# Vepna — Architecture & Planning Documentation

Vepna is a Czech-first, multi-tenant educational SaaS platform for teaching
programming in schools: AI tutor, interactive lessons, exercises, teacher
materials with RAG, progress/analytics, competitions, licensing.

**Status:** Phase 1 vertical slice. The repository contains API
infrastructure/AI adapters, identity and organization models, server-side
sessions, tenant policy boundaries, the school → class → student → lesson →
task → submission workflow, a real API-backed learning view, and a development
Compose stack for PostgreSQL/Redis/API/Web. Background workers, grading and
production deployment hardening remain roadmap work.

## Reading Order

| # | Document | Contents |
|---|----------|----------|
| 1 | [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md) | Complete system architecture, technology stack with justification, scaling path, repository layout |
| 2 | [`docs/DATABASE-DESIGN.md`](docs/DATABASE-DESIGN.md) | Full PostgreSQL schema, indexing, Row-Level Security tenancy model, retention |
| 3 | [`docs/SECURITY.md`](docs/SECURITY.md) | Threat model, authentication, authorization matrix, multi-tenant isolation, AI security, GDPR engineering |
| 4 | [`docs/AI-AND-RAG.md`](docs/AI-AND-RAG.md) | Inference abstraction, GPU worker queue, tutor pedagogy engine, RAG pipeline, file storage |
| 5 | [`docs/OPERATIONS.md`](docs/OPERATIONS.md) | Testing strategy, CI/CD, deployment, monitoring, backups, disaster recovery |
| 6 | [`docs/ROADMAP.md`](docs/ROADMAP.md) | Phased delivery plan (Phase 0–14), pilot design, technical & security risks, first build order |

## Ground Rules (from product requirements)

- Multi-tenant by design; School A can never read School B's data. Enforced in
  three independent layers (application scoping, PostgreSQL RLS, adversarial tests).
- The AI is never the authorization layer. All context is assembled by
  authorized code before the model sees anything.
- Build incrementally, phase by phase, with test gates between phases.
- First objective: one excellent pilot with one Czech school. Scale only after
  the pilot proves value.

## Local checks

The web app can be checked from `apps/web` with `npm ci`, `npm run lint`,
`npm run typecheck`, `npm test`, and `npm run build`. API checks require Python
3.12 plus the development extras from `apps/api/pyproject.toml`.

The migrations are run from `apps/api` with
`MIGRATE_DATABASE_URL=postgresql+psycopg://... alembic upgrade head`; the
runtime API must use a separate `VEPNA_DATABASE_URL` role with RLS enabled.

For a complete local stack, copy `.env.example` to `.env` and run
`docker compose --env-file .env -f infra/compose/dev.yml up --build`. In a second terminal,
set `VEPNA_DEV_SEED_PASSWORD` (12+ characters) and run the one-shot seed
command documented in [`infra/README.md`](infra/README.md). The seed is
development-only and never supplies production credentials.

## Decision Records

Architecture decisions are recorded as short ADRs in `docs/adr/` once Phase 0
starts. The summary table in `ARCHITECTURE.md §3` is the authoritative list.
