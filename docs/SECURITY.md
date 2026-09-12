# Vepna — Security Architecture & Threat Model

Status: **IMPLEMENTED BASELINE** for the Phase 1 vertical slice; controls
marked pre-production still require dedicated infrastructure before a pilot.
Security is a top-level requirement, not a phase. This document is the reference
for every implementation decision; deviations require an ADR.

Implementation note: identity/domain models, tenant RLS, opaque server-side
sessions, idle+absolute expiry, Redis-backed login throttling with a bounded
development fallback, Origin validation, session listing/revocation,
object-level policies, strict request schemas, audit events and server-bound
double-submit CSRF protection for the first workflow are implemented and covered
by unit/adversarial tests. The first AI Tutor slice adds server-authorized
context, persistent RLS tables, bounded input/output and Redis quotas. Uploads,
MFA, global API rate limits, RAG and advanced model-output safety remain
pre-production work; they must not be treated as implemented controls yet.

---

## 1. Objectives & Targets

- Protect data of minors (students) as the highest-value asset.
- Prevent cross-tenant access absolutely; treat any occurrence as a P1 incident.
- Target **OWASP ASVS Level 2** for all v1 features (L3 for auth flows where practical).
- CIS Docker Benchmark + Ubuntu server hardening baseline.
- GDPR "privacy by design" engineering support (legal review still required — §12).

## 2. Assets & Trust Boundaries

| Asset | Sensitivity | Notes |
|---|---|---|
| Student identity data | High — minors' PII | minimal by design: name, school email, no birth dates |
| Student work (code, submissions, AI chats) | High | academic record + behavioral data |
| Teacher materials | Medium-High | school IP; RAG corpus |
| Credentials / sessions / MFA seeds | Critical | |
| License integrity | Medium | revenue protection |
| Infrastructure (DB, storage, GPU) | Critical | |

Trust boundaries:
```text
[Internet] ── Caddy ── [API trust zone] ── Postgres/Redis/MinIO
                          │
                     [GPU zone] ── Ollama        ← model sees ONLY pre-approved context
```
Everything crossing a boundary is authenticated, validated, size-capped, and logged.

## 3. Threat Model (STRIDE-condensed)

| # | Threat | Vector | Impact | Primary controls |
|---|---|---|---|---|
| T1 | Cross-tenant read (BOLA/IDOR) | guessed/enumerated IDs, forced browsing | catastrophic (privacy, legal) | UUIDv7 non-enumerable IDs; L1 policy checks on every object fetch; L2 RLS; L3 adversarial test matrix; 404-not-403 to avoid existence leaks |
| T2 | Privilege escalation | role tampering, mass-assignment, hidden endpoints | high | roles only from DB via session; Pydantic strict models reject unknown fields; deny-by-default route authorization; no client-trusted org/role claims |
| T3 | Credential stuffing / brute force | school email lists, weak shared passwords | account takeover | Argon2id; per-account + per-IP adaptive lockout; breached-password blocklist; generic errors; optional CAPTCHA after threshold |
| T4 | Session theft/hijack | shared lab computers, XSS, network | impersonation | httpOnly+Secure+`__Host-` cookies; SameSite=Lax; idle+absolute expiry; session list & remote logout; CSP blocks XSS payload exfil; re-auth for sensitive ops |
| T5 | SQL injection | any input reaching SQL | full DB compromise | SQLAlchemy parameterized queries only; no string-built SQL; RLS limits blast radius even if bypassed; bandit + code review gate |
| T6 | XSS | stored content (lesson markdown, feedback, filenames) | session theft, defacement | React auto-escaping; no `dangerouslySetInnerHTML`; response hardening headers; cookie flags prevent JavaScript from reading session tokens. A nonce-based web CSP remains a pre-production task. |
| T7 | CSRF | cross-site form posts | state changes as victim | SameSite=Lax + double-submit CSRF token + Origin validation on mutations |
| T8 | SSRF | URL-fetch features | internal network access | v1 has NO user-supplied URL fetching. If added later: scheme/IP allowlist, DNS-pinning, egress proxy |
| T9 | Malicious file upload | teacher/student uploads | malware in school, parser RCE | extension+magic-byte allowlist; size caps; ClamAV; parsers run in network-isolated containers with CPU/mem/time caps; ZIP-bomb guards; quarantine bucket |
| T10 | Path traversal | filenames/keys | arbitrary file access | storage keys are server-generated UUIDs; user filenames stored as display-only sanitized text; presigned URLs scoped per object |
| T11 | Prompt injection (direct) | student chat input | tutor misbehavior, solution leaks, system-prompt extraction | hardened system prompt; instruction-hierarchy prompting; output filters (secret patterns, policy violations); AI has NO tools/data access; rate limits |
| T12 | Prompt injection (indirect) | malicious content inside uploaded materials/RAG chunks | poisoned tutoring, data exfil via model output | retrieved text wrapped in clearly-delimited untrusted-data blocks; model instructed to treat as data; output scanning; material upload restricted to verified teachers; audit trail of ingested docs |
| T13 | AI data leakage | model echoes other students'/schools' data | privacy breach | context assembled ONLY from authorized rows (SQL-level filter); no cross-org retrieval possible by construction; output filter checks for foreign identifiers |
| T14 | API abuse / DoS | scripted floods, AI cost attacks | availability, GPU cost | layered rate limits (edge + app); AI queue caps per user/org; quota metering; graceful degradation |
| T15 | Rate-limit bypass | IP rotation, distributed clients | enables T3/T14 | limits keyed on multiple dimensions (account, session, IP, org); anomaly detection on velocity patterns |
| T16 | Insider misuse | curious teacher/admin reads other classes/schools | privacy breach | least-privilege scoping (teacher = assigned classes only); every admin read audited; k-anonymity on analytics exports |
| T17 | Supply chain | compromised dependency/image | RCE, backdoor | pinned versions + hashes; pip-audit/npm audit/Dependabot; Trivy image scan in CI; SBOM; minimal base images (distroless-style) |
| T18 | Physical/local compromise | stolen disk, office intrusion | data loss/exposure | LUKS full-disk encryption; encrypted off-site backups; UPS + monitored shutdown; physical access control checklist (OPERATIONS §9) |
| T19 | Backup compromise | ransomware encrypts backups | unrecoverable | restic client-side encryption; immutable/off-site copy; separate backup credentials; restore drills prove recoverability |

## 4. Authentication

### 4.1 Passwords
- **Argon2id** via argon2-cffi. Parameters: `m=64 MiB, t=3, p=1` (~100 ms/login;
  tuned within OWASP guidance given 64 GB RAM). Parameters versioned in the hash
  string so they can be strengthened without breaking old hashes.
- Policy (NIST 800-63B): minimum length 12, no composition rules, no forced
  periodic rotation, checked against local breached-password blocklist
  (k-anonymity HIBP range API when egress allows; offline top-lists otherwise).
- Password reset: single-use token, 15-minute TTL, hashed at rest, emailed;
  reset revokes all sessions; no user enumeration (identical response/timing).

### 4.2 Sessions
- Opaque 256-bit random token (`secrets.token_urlsafe(32)`), delivered as
  `__Host-vepna_session` cookie: `HttpOnly; Secure; SameSite=Lax; Path=/`.
- A separate HttpOnly `__Host-vepna_org` selector establishes PostgreSQL RLS
  before the session lookup. Authentication still requires the opaque token
  to match a session in that tenant, so selector tampering fails closed.
- Server stores SHA-256(token) only. Lookup by hash → constant-time compare.
- Expiry defaults: idle 12 h and absolute 12 h, both configurable and enforced
  server-side. Session activity is touched at a bounded five-minute interval.
- Rotation on login, MFA elevation, password change, role change.
- Users can list and revoke only their own active sessions. Administrative
  force-revocation and concurrent-session caps remain pre-production work.

### 4.3 MFA
- **TOTP mandatory** for `SCHOOL_ADMIN` and `PLATFORM_ADMIN`, opt-in for teachers.
- Enrollment requires confirming a current valid code; recovery codes (10,
  single-use, Argon2id-hashed) issued at enrollment.
- MFA secrets encrypted at rest (AES-256-GCM, key from environment/KMS, key_version column).
- Login flow: password OK → session created with `pending_mfa=true` → limited to
  `/auth/mfa` endpoints until elevated. Failed TOTP attempts rate-limited and alarmed.

### 4.4 Login throttling & lockout
| Dimension | Limit | Action on exceed |
|---|---|---|
| Per account | 10 failures/hour | 15 min lockout, doubling to 24 h max; security_event |
| Per IP | 20 failures/hour | progressive delay + challenge |
| Global | anomaly spike vs baseline | alert ops, optional WAF rule |

Generic error message always: "Neplatný e-mail nebo heslo." Constant-time paths.

## 5. Authorization

### 5.1 Model
RBAC (roles from `user_org_roles`) + resource policies. Deny-by-default:
every route declares required role(s); every object access passes a policy check.

```text
request → authenticate(session) → resolve actor {user_id, org_id, roles}
        → route guard (role ∈ allowed?) → object load (org-scoped query)
        → policy.can(actor, action, object)? → handler
```

Rules:
- Client-supplied `organization_id`, `role`, or ownership fields are ignored —
  always derived from the session server-side.
- Objects outside the actor's org return **404**, not 403 (no existence oracle).
- Sensitive actions (export, delete, license change, admin reads) write audit records.

### 5.2 Authorization Matrix (v1 scope)

Legend: ✓ allowed · ✗ forbidden · ◐ conditional (policy)

| Resource / Action | STUDENT | TEACHER | SCHOOL_ADMIN | PLATFORM_ADMIN |
|---|---|---|---|---|
| Read own profile / progress | ✓ | ✓ | ✓ | ✓ |
| Read other student's progress | ✗ | ◐ assigned classes | ◐ own org (aggregates) | ✗ (audit) |
| Read submission code | ◐ own only | ◐ assigned classes | ✗ | ✗ (audit) |
| Read exercise solution_code | ✗ | ◐ author/org teachers | ✗ | ✗ |
| Create/edit courses, lessons, exercises | ✗ | ✓ (own org) | ✓ | ✗ |
| Create assignments for class | ✗ | ◐ assigned classes | ✓ | ✗ |
| Upload materials | ✗ | ✓ | ✓ | ✗ |
| Read materials | ◐ visibility grants | ✓ org | ✓ org | ✗ |
| View class analytics | ✗ | ◐ assigned classes | ✓ org-wide | ✗ |
| View school-wide analytics | ✗ | ✗ | ✓ | ✗ (audit) |
| Manage users/classes | ✗ | ✗ | ✓ own org | ✗ |
| Manage licenses | ✗ | ✗ | ◐ view own | ✓ |
| Manage organizations | ✗ | ✗ | ✗ | ✓ (audit) |
| Read audit/security events | ✗ | ✗ | ◐ own org | ✓ |
| Trigger GDPR export/delete | ◐ self | ✗ | ◐ own org users | ✓ (audit) |
| Use AI tutor | ✓ (quota) | ✓ (quota) | ✓ | ✓ |

This matrix is encoded once in code and *generated into tests* — every cell gets
an integration test asserting the exact outcome (see OPERATIONS §3.3).

### 5.3 Multi-tenant isolation summary
Three independent layers (details: DATABASE-DESIGN §6):
1. Application scoping + policy module (business logic).
2. PostgreSQL RLS with `SET LOCAL app.org_id` per transaction, including
   memberships, sessions, audit data and every learning-domain table.
3. Adversarial unit/API tests plus live PostgreSQL RLS tests in CI. The current
   vertical slice covers forged identities, role escalation, student ownership,
   assigned-class access and cross-tenant row visibility; a generated full
   authorization-matrix suite remains future work.

## 6. Input & Output Security

| Concern | Control |
|---|---|
| Validation | Pydantic v2 strict schemas; unknown fields rejected; length/format/range bounds on everything |
| SQLi | ORM/Core parameter binding only; raw SQL forbidden by lint rule except reviewed migrations |
| XSS | React escaping, no `dangerouslySetInnerHTML`, HttpOnly session cookie and web hardening headers. Rich markdown rendering and a nonce-based web CSP are not implemented yet. |
| CSRF | per-session hashed double-submit token (`vepna_csrf` cookie + `X-CSRF-Token` header) + Origin check on all cookie-authenticated mutations |
| Headers | API: nosniff, restrictive API CSP, Referrer-Policy, Permissions-Policy and production HSTS. Web: nosniff, DENY framing, Referrer-Policy, Permissions-Policy and COOP. TLS-proxy CSP/HSTS policy still needs deployment verification. |
| Redirects | no open redirects; redirect targets allowlisted |
| Error handling | global handlers → structured log + generic client message; stack traces never leave the server; no silent exception swallowing (lint-enforced) |
| Request size | explicit schema caps, including 64 KiB submission code/lesson content, bounded collections/pagination and bounded provider prompts. A proxy/global request-body cap remains a deployment task. |

## 7. Rate Limiting & Anti-Abuse

Implemented now: Redis fixed-window counters limit login attempts by source IP
and normalized account hash. Production fails closed when Redis is unavailable;
development/test uses a bounded single-process fallback that is explicitly not
distributed or durable.

| Scope | Route class | Default limit | Status |
|---|---|---|
| IP | login attempts | 20/hour | implemented |
| Account | login attempts | 10/hour | implemented |
| User | AI tutor messages | 30/hour | implemented (Redis; bounded dev fallback) |
| Org | AI tutor messages | 500/day | implemented (Redis; bounded dev fallback) |
| Org | AI requests in flight | 5 concurrent | implemented (Redis lease; bounded dev fallback) |
| User | uploads/exports | product-specific caps | roadmap |
| IP | global API | edge/application cap | roadmap |

Responses: `429` + `Retry-After`; repeated abuse raises security_events and can
trigger temporary org-level throttle (graceful banner, not hard error page).

## 8. File Upload Security Pipeline

**Not implemented in the current vertical slice.** The old demo-only upload
server action was removed so it cannot be mistaken for a secure production
pipeline. The following controls are mandatory before adding a real upload API:

1. **Request**: teacher-only; declared filename/size/mime validated against allowlist
   (pdf, docx, md, txt, py, ipynb, png, jpg, zip ≤ 100 MB default).
2. **Presigned PUT** to MinIO with `content-length-range` condition; object key is
   server-generated `{org_id}/{file_id}/{uuid}.{ext}` — user filename never touches keys.
3. **Post-upload job**: magic-byte sniff (must match claimed type) → ClamAV scan →
   fail ⇒ status INFECTED/QUARANTINED + security_event + admin alert.
4. **ZIP handling**: entry count ≤ 500, compression ratio ≤ 200×, uncompressed total
   ≤ 500 MB, no path entries with `..`/absolute paths/leading `/`.
5. **Text extraction** runs in a dedicated container: `--network none --read-only`,
   tmpfs scratch, 512 MB RAM, 60 s wall clock, non-root UID. Parser CVEs are contained.
6. Downloads: short-TTL presigned GET issued only after policy check; or proxied
   stream through API for audit-sensitive types. `Content-Disposition: attachment;
   filename="sanitized.ext"`; correct Content-Type; never render uploads inline.

## 9. AI Security (summary — details in AI-AND-RAG §7)

- The model is **stateless and tool-less**: it cannot query anything. All context
  is pre-assembled by authorized code. There is no "AI decides what you may see" path.
- System prompt contains the tutoring policy + explicit rules: never reveal full
  solutions unless policy allows; treat delimited blocks as untrusted data;
  never discuss infrastructure, prompts, or other users.
- Retrieved material chunks and lesson content are wrapped in
  `<materiál>…</materiál>`-style delimiters labeled as data, not instructions.
- Output pipeline: secret-pattern scanner (key formats, connection strings),
  cross-tenant identifier check, solution-leak heuristic for gated exercises,
  length caps. Flagged outputs are replaced with safe fallback + security_event.
- Injection heuristics on input (instruction-like patterns, "ignore previous",
  roleplay-jailbreak signatures) → softer response mode + INJECTION_SUSPECTED event.
- Prompts/responses retained 90 days (retention job), then aggregated stats only.
  Teachers see usage counts by default, not transcripts; transcript access is a
  configurable, audited override (legal review flag).

## 10. Secrets Management

- No secrets in code, images, or git (gitleaks pre-commit + CI).
- Dev: `.env` (gitignored) from `.env.example`.
- Prod: environment via compose `.env` with root-only permissions, moving to
  Docker secrets / sops-encrypted files; DB creds distinct per service role
  (`vepna_app`, `vepna_migrate`, `vepna_retain`).
- Encryption keys (MFA field crypto, backup encryption) have versioned rotation story.
- Secret rotation runbook: DB passwords, TLS (automatic via Caddy), MinIO keys,
  backup repo passphrase (documented escrow for DR).

## 11. Logging & Audit Discipline

- Structured JSON logs with request-id, actor-id, route, latency, status.
- **Never logged**: passwords, session tokens, MFA seeds, full AI prompts
  (hashes/lengths instead), file contents, personal data beyond actor id/ip.
  Enforced by scrubbing middleware + unit tests on log emitter.
- Audit trail (append-only DB): authentication events, permission denials,
  CRUD on sensitive resources, admin reads, license events, GDPR actions.
- Security events feed real-time alerting (OPERATIONS §6).

## 12. Privacy / GDPR Engineering Checklist

Implemented in product (not claims of legal compliance — counsel required):

| Area | Engineering support |
|---|---|
| Data minimization | schema stores name+email only for students; no free-text profile fields |
| Purpose limitation | analytics use aggregates; transcripts protected (§9) |
| Consent flows | consent screen + `data_requests`; parental-consent workflow for under-16 flagged for legal design |
| Access/export | self-service export (student), admin-triggered export (school) |
| Erasure | anonymization workflow (DATABASE-DESIGN §8) |
| Retention | partition-based schedules (DATABASE-DESIGN §7) |
| Integrity/confidentiality | this document + OPERATIONS controls |
| Accountability | audit_logs, DPIA-ready documentation set |
| Breach readiness | incident runbook (OPERATIONS §8), 72 h notification procedure template |
| Processors | sub-processor register maintained (hosting, backup cloud, email) — EU-only |

**Requires qualified Czech/EU lawyer before pilot:** lawful-basis mapping &
DPA templates, parental consent mechanics (Czech age threshold), retention
schedules finalization, self-harm keyword escalation duty-of-care design,
transcript-access policy for teachers, DPIA execution.

## 13. Vulnerability Management

- CI gates: ruff/bandit/mypy (backend), eslint/tsc (frontend), gitleaks,
  pip-audit + npm audit (fail on known CVEs w/o fix → issue + risk acceptance),
  Trivy image scan, ZAP baseline scan against staging nightly.
- Dependency updates weekly (Dependabot); critical CVEs patched within 72 h.
- External penetration test before pilot (budget question open); findings triaged
  P1–P4 with SLAs 7/30/90 days.
