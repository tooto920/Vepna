# Vepna — Architecture & Planning Documentation

Vepna is a Czech-first, multi-tenant educational SaaS platform for teaching
programming in schools: AI tutor, interactive lessons, exercises, teacher
materials with RAG, progress/analytics, competitions, licensing.

**Status:** Architecture proposed. Implementation has NOT started.
Phase 0 begins only after stakeholder approval of this documentation set.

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

## Decision Records

Architecture decisions are recorded as short ADRs in `docs/adr/` once Phase 0
starts. The summary table in `ARCHITECTURE.md §3` is the authoritative list.