# Vepna — Operations: Testing, Deployment, Monitoring, Backup & DR

Status: **IMPLEMENTED BASELINE + ROADMAP**.

Repository note: the current snapshot contains API/web foundations, identity
and learning-domain migrations, tenant policy tests, and unit-test gates. The
development Compose stack in `infra/compose/dev.yml` is runnable with Docker;
CI now provisions PostgreSQL/Redis for the live RLS integration test. Full
browser E2E and production deployment workflows described below remain roadmap
items. CI is kept honest by executing only the checks present today.

---

## 1. Environments & Promotion

| Env | Host | Data | Notes |
|---|---|---|---|
| dev | developer machine | synthetic seeds | `make dev` boots full stack via compose |
| staging | pilot server (or small VPS) | anonymized shape-identical copy | load/failure drills, pen test target |
| prod | hardened pilot server | real data | change window + approvals |

Promotion pipeline: PR → CI green → merge to `main` → auto-deploy staging →
smoke suite → manual approval → deploy prod (migrations run first, backward-compatible).

## 2. CI/CD (GitHub Actions)

| Pipeline | Stages | Gate |
|---|---|---|
| ci.yml | ruff+mypy · pytest · live PostgreSQL/Redis/RLS checks · web: eslint+tsc+vitest+build · real Compose Playwright workflow · dependency audits · image Trivy scan · gitleaks | all must pass for the relevant event |
| e2e.yml | Playwright against compose stack with FakeEngine + axe accessibility checks | nightly + pre-release |
| security.yml | ZAP baseline vs staging · Schemathesis fuzz of OpenAPI · dependency audit | nightly; findings → issues |
| deploy.yml | push GHCR · ssh deploy staging/prod (`compose pull && up -d`) · healthcheck gate · smoke tests · rollback on failure | manual approval per env |

Deploy discipline: migrations are expand-contract and run before new code;
rollback = previous image tags (DB stays compatible by design).

## 3. Testing Strategy

### 3.1 Pyramid
| Layer | Tooling | Scope | Target |
|---|---|---|---|
| Unit | pytest, Vitest | domain logic, policies, hint-ladder state machine, filters, quota math, chunker | ≥80% on domain modules |
| Integration | pytest + Compose services | API routes against real Postgres (RLS ON) + Redis; the current vertical slice covers its happy and adversarial paths; future jobs/uploads add their own service fakes | every protected route ≥1 happy + ≥1 denied path |
| Authz matrix | generated from SECURITY §5.2 table | every role × endpoint × tenant combination | 100% of matrix cells |
| E2E | Playwright | login→lesson→exercise→hint→submit; teacher assignment flow; admin analytics; AI chat (FakeEngine) | critical journeys |
| Contract | engine contract tests | OllamaEngine vs FakeEngine parity on envelope semantics | prevents backend drift |
| Property | hypothesis | policy functions over randomized actors/objects | invariant: org never crossed |

### 3.2 Load & stress (k6)
Profiles run in staging before pilot and after major changes:

| Scenario | Mix | Levels |
|---|---|---|
| browse | 70% page/API reads, 20% submissions, 10% AI chat | ramp 100→500→1 000→5 000 VU |
| ai-burst | 30 students fire chat within 60 s per class × N classes | measure queue wait, TTFT, drain time |
| upload-storm | teachers upload 50 MB materials concurrently | pipeline latency, disk IO |
| soak | 30% browse mix at 300 VU for 4 h | memory leaks, connection drift |

Pass criteria: error rate <0.5%, p95 within budgets (§4), no unbounded queue
growth, graceful 429s under saturation (not timeouts).

### 3.3 Failure drills (scripted in staging, expected behavior asserted)
1. kill one api replica → zero failed requests (LB health check).
2. kill gpu-worker mid-stream → SSE ends gracefully, job reclaimed by second worker or marked failed.
3. stop Ollama → breaker opens, degradation banner, non-AI unaffected.
4. restart Postgres → requests fail fast with 503 during outage, recover cleanly; sessions survive.
5. flush Redis → production login fails closed with 503 until Redis recovers;
   local single-process development uses a bounded, non-distributed fallback.
6. fill data disk to 95% in staging → alerts fire, uploads fail safe, DB survives.
7. network latency injection (toxiproxy 500 ms) → timeouts + retries behave, no cascading failure.
8. malicious request replay (IDOR sweep, oversized bodies, bad tokens) → security_events recorded.

### 3.4 Security testing
ZAP baseline nightly; Schemathesis property-fuzzing of the OpenAPI spec
(includes auth headers from the matrix); dedicated IDOR sweep tool iterating
every object route cross-tenant; gitleaks on every commit; annual external pen
test when budget allows (open question).

## 4. Performance Budgets / SLOs

| Metric | Budget |
|---|---|
| Non-AI API p95 | < 300 ms |
| Page LCP p75 | < 2.0 s |
| AI time-to-first-token p95 (queued incl.) | < 5 s at pilot load |
| Grading turnaround p95 | < 15 s |
| Availability (pilot) | 99% monthly (single server reality; honest target) |
| Error rate | < 0.5% of requests |

## 5. Deployment Topology (pilot server)

```text
compose services:
  caddy        :80/:443        TLS, HTTP/2, compression, basic edge limits
  web          Next.js         static + SSR
  api          FastAPI ×2      behind caddy upstream, /healthz + /readyz
  arq-worker   ×1              background jobs (uploads, rollups, retention)
  gpu-worker   ×1              AI jobs (scale-out ready)
  ollama       GPU             models: tutor-chat, bge-m3
  postgres     16+pgvector     NVMe, daily base backup + WAL archive
  redis        7 AOF           cache/sessions fallback/queues/pubsub
  minio        S3              files bucket, versioning
  clamav       clamd           scan sidecar
  sandbox-pool runner containers for grading (locked down per SECURITY §8)
  prometheus / grafana / loki / promtail / exporters (node, postgres, redis,
               minio, dcgm-gpu, blackbox)
```

Server provisioning checklist (Ubuntu 24.04 LTS): SSH keys only + disabled root
login, ufw default-deny, fail2ban, unattended-upgrades (security), chrony NTP,
LUKS on data volumes, smartd, Docker rootless-mode evaluation (else hardened
daemon config), separate non-login service users, auditd minimal rules.
All captured as a repeatable script + checklist doc, not tribal knowledge.

## 6. Monitoring & Alerting

Metrics (Prometheus): HTTP latency/error histograms per route class; DB pool +
query latency; Redis memory/queue depths; MinIO capacity; GPU util/VRAM/temp
(DCGM); AI queue wait/TTFT/tokens-per-sec; auth failure counts; business KPIs
(daily active students, exercises passed, AI messages).

Alert routing: Telegram bot + email; severity ladder:
| Alert | Condition | Severity |
|---|---|---|
| Disk usage | >80% warn / >90% critical | WARN/CRIT |
| API error rate | >2% for 5 min | CRIT |
| API p95 breach | >budget 15 min | WARN |
| AI queue depth | >100 for 10 min | WARN |
| AI fully unavailable | breaker open 10 min | HIGH |
| DB replication/backup age | backup >26 h old | HIGH |
| Cert expiry | <14 days | WARN |
| Security burst | lockouts/IDOR spikes | HIGH |
| GPU temp | >85 °C sustained | HIGH |
| Restore-test stale | >35 days | HIGH |

Logging: structlog JSON → Promtail → Loki; 30-day hot retention; PII scrubber
enforced by unit-tested middleware (SECURITY §11). Grafana dashboards-as-code:
Platform Health, AI Performance, Business KPIs, Security.

## 7. Backups

| What | Method | Schedule | Destination |
|---|---|---|---|
| PostgreSQL | pgBackRest full + differential + WAL archiving | full Sun, diff daily, WAL continuous | local HDD + encrypted off-site |
| Object files | restic snapshots (client-side encrypted) | nightly incremental | local HDD + EU cloud object store |
| Config/secrets | sops-encrypted repo copies + escrowed DR passphrase | on change | git + printed escrow |
| Grafana/system state | tar of configs | weekly | off-site bundle |

Retention: 7 daily / 4 weekly / 12 monthly (DB); 30 daily / 12 monthly (files).
Encryption everywhere client-side; backup credentials isolated from app credentials.

**Verification (a backup is proven only by restore):**
- Monthly automated restore test: latest backup → scratch container → schema
  sanity queries + row-count checksums → metric `backup_restore_success_timestamp`.
- Quarterly full DR drill: rebuild entire stack from backups onto clean host
  against a stopwatch; document actual RTO.

## 8. Disaster Recovery

Targets (initial, honest):
- **RPO ≤ 15 min** for database (WAL shipping); ≤ 24 h for files.
- **RTO ≤ 4 h** for full platform restore on replacement hardware.

Runbooks (docs/runbooks/, written in Phase 10, drilled quarterly):
1. Accidental data deletion → PITR to just-before event into parallel instance, verify, cut over.
2. Disk/server loss → provision clean host (provisioning script) → restore pgBackRest + restic → DNS switch.
3. Ransomware/corruption → restore from immutable off-site copy to clean host; investigate before touching originals.
4. Database corruption detected late → PITR to last known-good verification point.
5. Site loss (fire/flood/theft) → off-site copies only; cloud staging while hardware replaced.

Incident response basics: severity ladder P1–P4, on-call = founder initially,
P1 comms templates (school contact +, if personal data affected, 72 h GDPR
notification procedure — lawyer-reviewed template), post-mortems blameless and published internally.

## 9. Physical Infrastructure (pilot server room)

- UPS sized for server + network; NUT daemon triggers graceful shutdown at
  battery threshold; utility-failure alerting.
- A UPS is power smoothing, not a backup — data safety comes from §7.
- Cooling: intake/exhaust plan, temperature monitored (alert >35 °C ambient),
  dust filters cleaned on schedule.
- Fire: smoke detector above rack, extinguisher rated for electrical fires nearby.
- Physical access: locked room/rack, access logged; server BIOS/UEFI passwords;
  LUKS means stolen disks are useless without keys (keys never stored on the same disk).
- Network: wired primary; documented failover option (LTE backup) evaluated at pilot.
