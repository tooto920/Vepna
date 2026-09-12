# Vepna — Architecture & Planning Documentation

Vepna is a Czech-first, multi-tenant educational SaaS platform for teaching
programming in schools: AI tutor, interactive lessons, exercises, teacher
materials with RAG, progress/analytics, competitions, licensing.

**Status:** Local beta vertical slice. The repository contains API
infrastructure/AI adapters, identity and organization models, server-side
sessions, tenant policy boundaries, the school → class → student → lesson →
task publication → submission → teacher review workflow, role-specific real
API screens, deterministic fictional Czech seed data, Playwright coverage,
and a development Compose stack for PostgreSQL/Redis/API/Web. Background
workers, automated grading and production deployment remain roadmap work.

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

The migrations currently end at `0010_operations_hq_webauthn` and are run from `apps/api` with
`MIGRATE_DATABASE_URL=postgresql+psycopg://... alembic upgrade head`; the
runtime API must use a separate `VEPNA_DATABASE_URL` role with RLS enabled.

For the complete reproducible localhost workflow, including exact PowerShell
commands, seed identities, health checks and Playwright, follow
[`docs/LOCAL-DEVELOPMENT.md`](docs/LOCAL-DEVELOPMENT.md). The seed is
development-only, requires an explicitly chosen password and never supplies
production credentials.

School member provisioning, lifecycle, class assignment and account/session
management are documented in
[`docs/ADMIN-MEMBER-LIFECYCLE.md`](docs/ADMIN-MEMBER-LIFECYCLE.md).

The independent operator account, two-door Operations HQ vault and passkey
bootstrap/recovery procedures are documented in
[`docs/OPERATIONS-HQ.md`](docs/OPERATIONS-HQ.md).

## Decision Records

Architecture decisions are recorded as short ADRs in `docs/adr/` once Phase 0
starts. The summary table in `ARCHITECTURE.md §3` is the authoritative list.
