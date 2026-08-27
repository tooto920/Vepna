# Vepna — System Architecture

Status: **IMPLEMENTED BASELINE + ROADMAP**. The modular-monolith foundation,
identity/tenancy boundary and first learning workflow are implemented; the
remaining product capabilities below are incremental roadmap work.
Related: [DATABASE-DESIGN](DATABASE-DESIGN.md) · [SECURITY](SECURITY.md) ·
[AI-AND-RAG](AI-AND-RAG.md) · [OPERATIONS](OPERATIONS.md) · [ROADMAP](ROADMAP.md)

---

## 1. Product Summary

Vepna is a multi-tenant SaaS for Czech schools that teaches programming. It
combines an interactive curriculum (lessons, exercises, auto-graded submissions)
with a pedagogically constrained AI tutor (hints before solutions, level
adaptation), teacher tooling (assignments, materials, analytics), school-level
analytics for principals, competitions, and organization-based licensing.

Non-goals for v1: generic chatbot, public social features, mobile apps, English
market, real-time collaborative editing.

## 2. Architectural Principles

1. **Tenant isolation is structural.** Every tenant table carries `organization_id`;
   PostgreSQL Row-Level Security is a second, independent enforcement layer;
   adversarial tests are the third. No feature ships if it can be reached cross-tenant.
2. **The backend is the only authority.** Frontend permissions are UX only.
   Client-supplied role/org/ownership claims are never trusted.
3. **Modular monolith first.** One deployable API with strict internal module
   boundaries. Microservices are extracted later only where load or team structure
   demands it. Premature distribution is the most common startup killer.
4. **AI is a replaceable subsystem.** Application code depends on a narrow
   `InferenceEngine` interface, never on Ollama specifics. GPU workers are cattle:
   any one can die without user-visible failure beyond AI degradation.
5. **Graceful degradation.** If AI is down, lessons, exercises, submissions,
   materials and dashboards keep working. The UI says "AI temporarily unavailable",
   it does not break pages.
6. **Privacy by design.** Data minimization, append-only audit logs, retention
   schedules, export/delete workflows from Phase 1, not bolted on later.
7. **Boring technology.** Proven components (Postgres, Redis, Docker) over novel
   ones. Innovation budget is spent on the tutor pedagogy and Czech-language AI
   quality — the actual differentiators.
8. **Test-gated phases.** A phase is not "done" until its tests (unit, integration,
   authorization matrix, E2E) pass in CI. No manual deployment steps, ever.

## 3. Key Decisions (ADR Summary)

| ID | Decision | Choice | Main alternative considered | Rationale |
|----|----------|--------|------------------------------|-----------|
| ADR-001 | Service topology | Modular monolith (FastAPI) + separate GPU worker service | Microservices from day 1 | Pilot-scale simplicity; module boundaries preserve extraction options |
| ADR-002 | Database | PostgreSQL 16 + pgvector, shared schema w/ `organization_id` + RLS | DB-per-tenant; separate vector DB | RLS gives DB-enforced isolation; one engine to operate; pgvector sufficient to ~10⁶ chunks |
| ADR-003 | Backend language | Python 3.12 / FastAPI / SQLAlchemy 2.0 / Pydantic v2 | Node (NestJS), Go | Best AI/text-processing ecosystem (PDF/DOCX parsing, embeddings), async-native, typed end-to-end with mypy strict |
| ADR-004 | Frontend | Next.js (App Router) + TypeScript strict | Vite SPA, Remix | SSR dashboards, file-based routing per role area, mature i18n (next-intl) for cs→en expansion |
| ADR-005 | Auth sessions | Server-side opaque session tokens in httpOnly cookies | JWT in localStorage | Revocable instantly, immune to XSS token theft, fits school shared-computer reality |
| ADR-006 | Cache/queue/pubsub | Redis 7 | RabbitMQ, Kafka | One dependency covers rate limits, sessions, ARQ jobs, AI job streams, SSE fan-out, leaderboards |
| ADR-007 | Background jobs | ARQ (asyncio, Redis-backed) | Celery | Async-native matches FastAPI; tiny; typed; Celery's asyncio story is poor |
| ADR-008 | AI job pipeline | Custom Redis Streams consumer-group queue with priorities + cancellation | Same ARQ queue | Interactive streaming jobs need token streaming back, mid-flight cancel, heartbeats — different semantics than fire-and-forget tasks |
| ADR-009 | Inference backend | Ollama behind `InferenceEngine` protocol | Direct llama.cpp bindings, hosted APIs | Swap to vLLM/hosted without touching app code; Ollama is trivially operable at pilot scale |
| ADR-010 | Object storage | MinIO (S3 API), versioning on | Files on disk, BLOBs in Postgres | S3-compatible = portable to cloud/S3 later; lifecycle & versioning built in |
| ADR-011 | Orchestration | Docker Compose (pilot) → Compose multi-host → optional K8s | Kubernetes day 1 | K8s ops cost unjustified below ~5 nodes; compose files stay as the local/dev truth |
| ADR-012 | Primary keys | UUIDv7 (app-generated) | BigSerial, UUIDv4 | Non-enumerable (security), time-sortable (index locality) |
| ADR-013 | Reverse proxy/TLS | Caddy | Nginx, Traefik | Automatic HTTPS incl. internal CA for LAN staging; minimal config surface |
| ADR-014 | Embeddings | bge-m3 (1024-dim, multilingual incl. Czech) via Ollama/sentence-transformers | OpenAI embeddings, nomic-embed-text | Czech quality matters more than convenience; keeps data on-prem (GDPR); nomic is weak multilingually |

## 4. Technology Stack

### Backend (`apps/api`)
| Concern | Choice |
|---|---|
| Framework | FastAPI (async), Uvicorn workers behind Gunicorn |
| ORM / migrations | SQLAlchemy 2.0 (typed, `Mapped[]`), Alembic |
| Validation | Pydantic v2 strict models on every boundary |
| AuthN | argon2-cffi (Argon2id), pyotp (TOTP MFA), `secrets`-based opaque tokens (SHA-256 stored) |
| Background jobs | ARQ |
| Text extraction | pypdf, python-docx, markdown-it-py (parsers run sandboxed — see SECURITY §9) |
| Observability | structlog JSON logs, Prometheus client, OpenTelemetry-ready |
| Testing | pytest, pytest-asyncio, testcontainers, Schemathesis, hypothesis (property tests on authz policies) |
| Quality gates | ruff, mypy `--strict`, bandit, pip-audit |

### Frontend (`apps/web`)
| Concern | Choice |
|---|---|
| Framework | Next.js 14+ App Router, React Server Components where sensible |
| Language | TypeScript `strict` |
| Styling | Tailwind CSS + custom design-token layer (black/white/gray, subtle radii, system UI type stack — full Czech diacritics support) |
| Components | In-house design system ("Vepna UI"), shadcn/ui-style primitives as base |
| Data | TanStack Query + typed API client generated from OpenAPI |
| State | URL state + server state; Zustand only for ephemeral UI state |
| i18n | next-intl, `cs` default locale, `en` scaffolded |
| Testing | Vitest (unit), Playwright (E2E), axe-core (accessibility in CI) |

### Data & Infrastructure
| Concern | Choice |
|---|---|
| Database | PostgreSQL 16 + pgvector, HNSW indexes |
| Cache/queues | Redis 7 (AOF everysec) |
| Object storage | MinIO (S3 API), versioning enabled |
| Antivirus | ClamAV clamd sidecar |
| Code-execution sandbox | Docker containers: no network, read-only rootfs, tmpfs `/tmp`, cgroup CPU/mem/pids caps, wall-clock timeout; gVisor (`runsc`) runtime when available |
| Proxy/TLS | Caddy 2 |
| Monitoring | Prometheus + Grafana + Loki + Promtail; exporters: node, postgres, redis, minio, NVIDIA DCGM, blackbox |
| CI/CD | GitHub Actions → GHCR images → `docker compose pull && up -d` deploy with healthcheck gating |
| Backups | pgBackRest (DB + WAL archiving), restic (files, encrypted, off-site) |

## 5. System Context

```text
                    ┌─────────────────────────────┐
                    │        Internet / School     │
                    │  networks (PC labs, BYOD)    │
                    └──────────────┬──────────────┘
                                   │ HTTPS
                    ┌──────────────▼──────────────┐
                    │   Caddy (TLS, HTTP/2, WAF-   │
                    │   capable, rate-limit edge)  │
                    └──────┬───────────────┬──────┘
                           │               │
              ┌────────────▼───┐   ┌───────▼────────┐
              │  web (Next.js) │   │ api (FastAPI)  │──┐
              │  static + SSR  │   │  ×2 replicas   │  │
              └────────────────┘   └───┬────┬───┬───┘  │
                                       │    │   │      │
        ┌──────────────────────────────│────│───│──────┼─────────────┐
        │                  ┌───────────▼┐ ┌─▼───▼──┐ ┌─▼───────────┐ │
        │  private network │ PostgreSQL │ │ Redis  │ │ MinIO (S3)  │ │
        │                  │ 16+pgvector│ │ 7      │ │ + ClamAV    │ │
        │                  └────────────┘ └─┬──────┘ └─────────────┘ │
        │                                   │                        │
        │                     ┌─────────────┼──────────────┐         │
        │              ┌──────▼─────┐  ┌────▼─────┐  ┌─────▼──────┐  │
        │              │ ARQ worker │  │ AI queue │  │ observab.  │  │
        │              │ (jobs)     │  │ (Redis   │  │ Prometheus │  │
        │              └────────────┘  │ Streams) │  │ Grafana    │  │
        │                              └────┬─────┘  │ Loki       │  │
        │                                   │ lease jobs       │  │
        │                            ┌──────▼───────┐          │  │
        │                            │ gpu-worker   │──────────┘  │
        │                            │ ×N (cattle)  │  metrics    │
        │                            └──────┬───────┘             │
        │                                   │ HTTP                │
        │                            ┌──────▼───────┐             │
        │                            │ Ollama       │             │
        │                            │ LLM + embed  │             │
        │                            └──────────────┘             │
        └─────────────────────────────────────────────────────────┘
```

## 6. API Module Map (modular monolith)

All modules live under `apps/api/src/vepna/`. Cross-module calls go through
exposed service interfaces, never by reaching into another module's tables.

| Module | Responsibility | Example routes |
|---|---|---|
| `identity` | users, passwords, sessions, MFA, login throttling | `POST /auth/login`, `POST /auth/mfa`, `POST /auth/logout` |
| `orgs` | organizations, memberships, roles, settings | `GET /org`, `POST /org/users` |
| `academics` | classes, courses, lessons, exercises, assignments | `POST /classes/{id}/assignments` |
| `submissions` | submission intake, grading orchestration, attempts | `POST /items/{id}/submissions` |
| `sandbox` | code-runner pool management (never user-facing directly) | internal |
| `tutor` | AI conversation orchestration, hint ladder, quotas | `POST /conversations/{id}/messages` (SSE) |
| `materials` | upload sessions, scanning status, visibility, sharing | `POST /materials/upload-url` |
| `rag` | ingestion pipeline, chunk/embedding storage, retrieval API (internal to tutor) | internal |
| `progress` | progress events, streaks, achievements | `GET /me/progress` |
| `competitions` | competition CRUD, scoring, cached leaderboards | `GET /competitions/{id}/leaderboard` |
| `analytics` | rollup queries, dashboards payloads, k-anonymity enforcement | `GET /analytics/classes/{id}` |
| `licensing` | license state, seat counting, enforcement signals | `GET /org/license` |
| `audit` | immutable audit/security event writers + admin readers | `GET /admin/security-events` |
| `shared` | config, DB session w/ tenant context, telemetry, errors, rate limits | — |

## 7. Critical Flows

### 7.1 Login (+MFA for admins)

```text
Browser            Caddy           API                 Redis        Postgres
  │ POST /auth/login │               │                    │             │
  ├─────────────────►├──────────────►│                    │             │
  │                  │  rate-limit check (per IP, per account)         │
  │                  │               ├── argon2 verify ────────────────►│
  │                  │               │◄── user + roles ────────────────┤
  │                  │               ├── create session (opaque token)─►│
  │                  │               │    store SHA-256(token), TTL     │
  │ ◄── Set-Cookie __Host-vepna_session (HttpOnly, Secure, SameSite=Lax)
  │ ◄── Set-Cookie vepna_csrf (double-submit)
  │                  │               │  if role ∈ {SCHOOL_ADMIN, PLATFORM_ADMIN}
  │ ◄── {mfa_required:true}          │  → session marked pending_mfa
  │ POST /auth/mfa {totp}            │  verify TOTP → elevate session, audit
```

### 7.2 AI tutoring turn (streaming)

```text
Student → API: POST /conversations/{id}/messages {text}
API:
  1. authenticate session, authorize conversation ownership (404 on mismatch)
  2. enforce quota (license + per-user rate limit) → 429 if exceeded
  3. assemble context SERVER-SIDE:
       lesson/exercise metadata (authorized read)
       student level profile (from progress module)
       progressive-hint state (attempts so far)
       RAG chunks: SELECT ... WHERE org_id=:org AND visibility permits actor
  4. build messages: hardened system policy + delimited untrusted context +
     sanitized user text; NEVER let model output trigger data access
  5. enqueue job {priority=interactive, reply_channel} on Redis Stream
GPU worker:
  6. XREADGROUP lease → heartbeat loop → call InferenceEngine.chat()
  7. publish tokens to reply channel; final message persisted by worker callback
API:
  8. bridge reply channel → SSE stream to browser
  9. post-filters: secret patterns, cross-tenant identifiers, solution-leak heuristics
 10. persist ai_message + ai_usage counters; update hint state
Failure: worker dead / breaker open → SSE emits graceful "AI unavailable" event;
lesson/exercise flows unaffected.
```

### 7.3 Material upload → RAG-ready

```text
Teacher → API: request upload (filename, size, mime)
API: validate allowlist + size cap → issue presigned PUT (MinIO, content-length-range)
Teacher/browser → MinIO: PUT object under {org_id}/{material_id}/{uuid}.{ext}
API (ARQ job): magic-byte sniff → ClamAV scan → extract text (sandboxed parser container)
  → chunk (structure-aware, ~512 tok, overlap) → embed (bge-m3) → INSERT material_chunks
  (org_id, scope columns, tsv, vector) → material.status=ready
Any stage fails → status=failed + reason surfaced to teacher; object quarantined.
```

### 7.4 Exercise submission & grading

```text
Student → API: POST /items/{id}/submissions {code, language}
API: authorize (enrolled, assignment open, attempt limit) → persist submission
  → enqueue grade job (priority=batch)
Sandbox runner (container pool):
  run student code against exercise tests: --network none --read-only,
  tmpfs /tmp, mem 256MB, cpu 0.5 core, wall 10s, output cap 64KB
Result → score, per-test pass/fail, safe stderr excerpt → submission_runs row
Tutor hook: failures feed hint-ladder state; AI explanation offered (if AI healthy).
```

## 8. Frontend Architecture

Route groups mirror roles; shared design system underneath:

```text
apps/web/src/app/
├── (auth)/            login, mfa, password reset, consent screens
├── (student)/         dashboard, course player, exercise view, AI tutor panel,
│                      competitions, achievements, my progress
├── (teacher)/         classes, assignments builder, materials library,
│                      class analytics, student detail
├── (school-admin)/    school overview, teachers/students/classes mgmt,
│                      license usage, settings, security alerts
├── (platform)/        Vepna staff: orgs, billing, infra health, audits
└── api/               BFF passthroughs only when needed (cookies are same-origin)
```

Design system: token layer (`--color-*`, `--radius-*`, `--space-*`) enforcing the
black/white/gray professional aesthetic; system UI type stack; 6px radius; dense data tables
for teachers/admins vs. calmer spacing for students; WCAG 2.1 AA target verified
by axe in CI; all interactive states keyboard-reachable; Czech typography checked
(diacritics rendering, line-height for háčky/čárky).

Role areas feel different (student = guided/encouraging, teacher = dense/efficient,
principal = summary/trend-focused) but share components, so consistency is free.

## 9. Scaling Path

| Stage | Trigger | Change |
|---|---|---|
| S0 — pilot | now | Single server: Caddy, api×2, web, Postgres, Redis, MinIO, 1×gpu-worker, monitoring. Compose. |
| S1 — split data | DB CPU >60% sustained, or RAM pressure | Move Postgres to dedicated node (NVMe); Redis stays or moves; backups follow |
| S2 — horizontal API | p95 latency budget breached at target concurrency | api×N behind Caddy upstreams; add PgBouncer (transaction pooling — compatible with `SET LOCAL` tenancy); second gpu-worker node |
| S3 — read scaling | Analytics queries compete with OLTP | Streaming replica for analytics; monthly partitions for events/logs; consider dedicated vector index (Qdrant) only if pgvector recall/latency degrades |
| S4 — resilience | Revenue depends on uptime | Second site / cloud DR target, managed Postgres with PITR, LB with health-checked failover, multi-AZ object storage |

Registered users ≠ concurrent AI load. AI capacity is governed by queue depth and
per-license concurrency caps, not by user count (see AI-AND-RAG §5).

## 10. Repository Layout

```text
vepna/
├── apps/
│   ├── web/                     # Next.js frontend
│   └── api/                     # FastAPI modular monolith
│       ├── src/vepna/<modules>  # see §6
│       ├── alembic/             # migrations (expand-contract discipline)
│       └── tests/{unit,integration,authz,e2e_api}
├── services/
│   └── gpu-worker/              # inference worker (own image, own scaling)
├── infra/
│   ├── compose/{dev,staging,prod}.yml
│   ├── caddy/                   # Caddyfile(s)
│   ├── grafana/                 # dashboards-as-code, alert rules
│   ├── backup/                  # pgBackRest & restic configs, restore-test job
│   └── server/                  # provisioning checklist + hardening script
├── docs/                        # this documentation set + adr/
├── .github/workflows/           # ci.yml, security.yml, deploy.yml
└── Makefile                     # make dev / test / lint / migrate / seed ...
```

## 11. Environments

| Env | Where | Data | Purpose |
|---|---|---|---|
| dev | developer machine (compose) | synthetic seeds | daily work; hot reload |
| staging | pilot server (or cheap VPS) | anonymized copy of prod shape | deploy target, load/failure drills, pen test |
| prod | pilot server (hardened) | real data | live pilot |

Promotion: `main` → CI green (lint, types, unit, integration, authz-matrix, build,
image scan) → manual approval → staging auto-deploy → smoke suite → manual approval → prod.

## 12. Assumptions & Open Questions

Assumptions (correct me where wrong):
- Initial hardware: one Linux server, 64 GB RAM DDR4, one NVIDIA GPU (model TBD),
  NVMe system/data disk, HDD for backups/archives, UPS present.
- Team size assumption for roadmap estimates: 1–2 experienced developers.
- Off-site backup destination will be an EU cloud object store (e.g., Hetzner
  Storage Box / Backblaze B2 EU region) — budget line required.

Open questions needing stakeholder input:
1. GPU model/VRAM → determines default chat model size (see AI-AND-RAG §3).
2. Is there budget for an external penetration test before the pilot? (Strongly recommended.)
3. Who engages the Czech lawyer/DPO for GDPR review, and when? (Required before real student data.)
4. Will schools require integration with Czech school information systems
   (Bakaláři, Škola Online) for roster import at pilot time, or is CSV import enough?
   (Recommendation: CSV import for MVP, IS integrations post-pilot.)
