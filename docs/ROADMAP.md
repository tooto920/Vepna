# Vepna — Development Roadmap, Risks & First Build Order

Status: **PROPOSAL** — awaiting approval before Phase 0.
Estimates assume 1–2 experienced developers; phases overlap where noted.
Every phase has explicit **exit criteria** — a phase is not done until they pass.

---

## 1. Guiding Philosophy

- Vertical slices over horizontal layers: each phase ships something usable end-to-end.
- Test gates between phases (OPERATIONS §3); no phase starts with red CI.
- The pilot is the product's first real customer — optimize Phases 0–13 for
  "one school, one class, excellent", not "many features, shallow".
- Defer: payments automation, English locale content, IS integrations,
  mobile apps, multi-region.

## 2. Phase Plan

| Phase | Scope | Key deliverables | Exit criteria | Est. |
|---|---|---|---|---|
| **0** | Foundations | Monorepo scaffold; CI pipelines; compose dev env; Alembic baseline schema incl. RLS; FastAPI skeleton (config, tenant middleware, health, structured logging, error handling); Next.js shell + design tokens; ADR records; threat-model review | `make dev` boots stack; fresh DB migrates cleanly; RLS cross-org test passes; CI green on empty features | 1–2 wk |
| **1** | Identity & tenancy | Argon2id auth; sessions; MFA (TOTP) for admins; org/user/class CRUD; role assignment; login throttling; audit + security events; GDPR export/delete scaffolding | Authz matrix tests 100% green; IDOR sweep clean; brute-force drill behaves; E2E login/logout/MFA | 2–3 wk |
| **2** | Dashboards shell | Role-based route groups; design system components; student/teacher/admin home pages with real data stubs; cs i18n pipeline | Playwright journeys per role; axe AA checks pass; LCP budget met | 1–2 wk |
| **3** | Curriculum & grading | Courses/lessons/exercises UI+API; assignments; submission intake; sandboxed Python grader; attempt limits; hint-ladder data model | Grading sandbox escape-test suite passes; load test 500 VU browse mix within budgets | 3–4 wk |
| **4** | AI tutor core | InferenceEngine + Ollama impl; Redis Streams queue; gpu-worker service; SSE streaming chat; hint state machine; quotas/rate limits; degradation banner; FakeEngine in CI | AI-burst k6 scenario drains gracefully; GPU-kill drill degrades gracefully; eval harness v1 reports baseline scores | 3–4 wk |
| **5** | Progress & motivation | progress_events pipeline; daily rollups job; streaks; achievements; student progress views | Rollup correctness property tests; dashboard queries p95 <300 ms at 12 mo synthetic data | 1–2 wk |
| **6** | Materials & files | Upload flow (presigned PUT); ClamAV scanning; sandboxed extraction; materials library w/ visibility rules; download authorization | Upload security suite (malware sample, zip bomb, traversal names, type confusion) all rejected correctly | 2–3 wk |
| **7** | RAG | Chunk/embed/index pipeline; hybrid retrieval; cited answers in tutor; teacher feedback loop | Retrieval permission tests (cross-class/cross-org impossible by SQL); citation validation; Czech retrieval quality check vs golden set | 2–3 wk |
| **8** | Analytics | Teacher class analytics; principal school dashboard; k-anonymity enforcement; trends from rollups | Analytics authz matrix green; aggregate numbers reconcile against events in tests | 2 wk |
| **9** | Licensing | License CRUD; seat counting (30-day active basis); threshold events; enforcement ladder (warn→restrict); anomaly signals | Seat-limit simulation tests; over-seat behavior matches ladder spec | 1–2 wk |
| **10** | Reliability (continuous from Ph.4, completes here) | Full monitoring/alerts; backup automation + restore tests; runbooks; failure drills 1–8 executed | All drills documented with observed behavior; restore test automated and passing | 2 wk |
| **11** | Security hardening | ASVS L2 self-assessment; ZAP/Schemathesis findings fixed; pen test (if funded) remediation; secrets rotation drill | Zero open high/critical findings | 1–2 wk |
| **12** | Load campaign | Full k6 matrix (100→10 000 VU profiles), tuning, capacity write-up | Pass criteria met at target levels; bottlenecks documented w/ next-stage plan | 1–2 wk |
| **13** | Pilot | One school, one class (~15–30 students), real teacher; instrumentation; weekly feedback iterations | Pilot metrics (§3) collected ≥6 weeks; go/no-go review | 4–6 wk |
| **14** | Production readiness | Post-pilot fixes; scale-out per S1/S2 triggers; sales/licensing polish; legal artifacts finalized | Production readiness review signed off | ongoing |

Total to pilot start: roughly **24–32 weeks** of focused work.

## 3. Pilot Design

Setup: one partner school, one class, one enthusiastic teacher, CSV roster import,
teacher-trained in 90 minutes. Instrumentation from day one:

| Metric | Source |
|---|---|
| Weekly active students / activation rate | sessions + progress events |
| Exercises completed per student per week | rollups |
| Hint usage vs solution reveals (pedagogy signal) | progress_events |
| AI helpfulness rating ("pomohlo/nepomohlo") + sampled quality review | tutor module |
| Teacher satisfaction (biweekly interview, NPS) | manual |
| Uptime, p95 latencies, incident count | Grafana |
| Task completion improvement pre/post unit tests | submissions vs baseline quiz |

Cadence: weekly release train during pilot; every Friday review metrics +
top-3 friction points; kill or fix anything students avoid using.
Success bar to proceed past pilot: sustained weekly engagement >60% of class,
teacher wants to continue next semester, zero P1 privacy/security incidents.

## 4. Licensing Enforcement Ladder (graceful)

1. **Detect**: seat count (distinct active students, trailing 30 d) crosses 90% of licensed seats → info event.
2. **Alert**: 100% → notify school admin in-app + email; overage recorded in license_events.
3. **Warning period**: 14 days grace — full functionality, prominent banner.
4. **Restrict**: new student activations blocked; existing students unaffected until term end (contractual).
5. **Suspend**: only after contractual notice period; read-only archive mode.
6. **Escalate**: legal route per contract — never technical hostage-taking of student data;
   schools can always export their data.

Anomaly signals feeding the same ladder: same account used from many IPs concurrently
(>4 devices), seat count jumping mid-semester, mass identical-password patterns
(detected at creation time only as weak-password warning). IP is one signal among
several — never the sole basis for any decision.

## 5. Top Technical Risks

| # | Risk | L×I | Mitigation | Early signal |
|---|---|---|---|---|
| R1 | Local GPU can't handle classroom bursts acceptably | M×H | queue caps + quotas bound demand; capacity math §AI-5; second GPU node path ready; fast small model tier | ai-burst k6 drain times |
| R2 | Open-model Czech tutoring quality below bar | M×H | eval harness BEFORE pilot (Phase 4 exit); benchmark 3–4 candidates; prompt engineering + few-shot; fallback: larger model or hosted API for non-sensitive paths | eval scores |
| R3 | Student code sandbox escape | L×Critical | hardened containers + gVisor when available; escape-test suite as phase gate; no network; resource caps | red-team exercises |
| R4 | Single-server SPOF during pilot | H×M | honest 99% SLO; backups + 4 h RTO; pilot scheduled with maintenance windows; S1 split planned | incident log |
| R5 | pgvector recall/perf degrades at scale | L×M | hybrid FTS fallback; reranker; Qdrant extraction path designed-in | retrieval latency dashboards |
| R6 | Scope creep kills timeline | H×H | this roadmap is the contract; new ideas → backlog gate after pilot | phase slippage |
| R7 | Parser vulnerabilities (PDF/DOCX) | M×M | sandboxed extraction containers, ClamAV, allowlists, quick patch cadence | CVE feeds |
| R8 | Team bus factor (1–2 people) | M×M | docs-as-code (this set), ADRs, runbooks, boring tech, IaC scripts | — |

## 6. Top Security Risks

| # | Risk | L×I | Mitigation |
|---|---|---|---|
| S1 | Cross-tenant data leak (IDOR/BOLA) | M×Critical | 3-layer isolation + generated adversarial matrix in CI + 404 semantics + pen test |
| S2 | Indirect prompt injection via uploaded materials | M×High | delimited untrusted context, output filters, teacher-only uploads, audit trail |
| S3 | Minors' data mishandled (GDPR) | M×Critical | minimization, retention jobs, DPIA + lawyer engagement BEFORE real data, breach runbook |
| S4 | Credential stuffing on school accounts | H×High | Argon2id, lockouts, breached-password checks, MFA for admins, anomaly alerts |
| S5 | Session theft on shared lab computers | M×High | short idle expiry, session list/remote logout, concurrent-session cap, re-auth for sensitive ops |
| S6 | Malicious upload reaching a school machine | L×High | AV + sandboxed parsing + attachment-only downloads + quarantine |
| S7 | License circumvention (shared accounts) | M×Medium | session caps, device/anomaly signals, seat counting on activity not accounts |
| S8 | Secrets leakage via logs/repos | L×High | scrubbing middleware tested, gitleaks, secret rotation runbook |

## 7. What Gets Built First (upon approval)

Phase 0 concrete task list:
1. Git init, monorepo skeleton per ARCHITECTURE §10, editorconfig, pre-commit (ruff, mypy, eslint, gitleaks).
2. GitHub Actions: ci.yml (lint/type/test/build/scan) wired to placeholder suites.
3. `infra/compose/dev.yml`: postgres16-pgvector, redis7, minio, mailpit, api (reload), web (dev), ollama profile.
4. Alembic baseline migration: organizations, users, user_org_roles, sessions, mfa_factors, audit_logs, security_events, system_settings + RLS policies + DB roles + seed factories.
5. FastAPI skeleton: pydantic-settings config, request-id logging, tenant `SET LOCAL` session dependency, `/healthz` `/readyz`, global error handlers, Prometheus metrics endpoint.
6. Next.js skeleton: token-based theme, `(auth)` group with login page calling API contract, cs locale wiring.
7. Docs: ADR template + record ADR-001…014; threat-model sign-off checklist.

Exit review with stakeholders → Phase 1 begins.

## 8. Decision Log Status

All ADR-001…014 summarized in ARCHITECTURE §3 await formal recording in
`docs/adr/` during Phase 0. Open stakeholder questions are listed in
ARCHITECTURE §12 (GPU model, pen-test budget, legal counsel timing, school-IS
integration scope).