# Vepna — Database Design (PostgreSQL 16 + pgvector)

Status: **IMPLEMENTED BASELINE + ROADMAP**. The identity slice and the first
learning workflow (`school_classes`, class memberships, teacher assignments,
courses, lessons, assignments and submissions) are implemented in migrations
`0001_identity_tenancy.py` and `0002_learning_domain.py`. The remaining tables
below continue to follow the expand-contract plan.

---

## 1. Principles

1. **UUIDv7 primary keys**, app-generated (`uuid` column type). Non-enumerable,
   time-ordered for index locality.
2. **Every tenant-owned table has `organization_id uuid NOT NULL REFERENCES organizations(id)`**
   plus a leading `(organization_id, …)` index. No exceptions.
3. **Row-Level Security (RLS)** enabled and `FORCE`d on all tenant tables.
   The application connects as a non-owner role (`vepna_app`) so RLS always applies.
4. **Append-only logs**: `audit_logs`, `security_events`, `progress_events`,
   `ai_usage`, `license_events`. `REVOKE UPDATE, DELETE` from the app role;
   retention jobs run as a dedicated role.
5. **`timestamptz` everywhere** (UTC stored; Europe/Prague applied at the edge).
6. **Soft delete only where required** (users, materials); hard delete with
   cascade elsewhere. GDPR deletion is an explicit workflow, not a cascade accident
   (see §8).
7. **Constraints over conventions**: FKs, CHECKs, UNIQUEs encode invariants in the DB.
8. Migrations via Alembic using **expand-contract**: add new columns/tables →
   deploy code that writes both → backfill → switch reads → drop old. Never
   breaking deploys.

## 2. Domain Map

```text
organizations ─┬─ users ── user_org_roles        (identity & tenancy)
               ├─ sessions, mfa_factors          (auth state)
               ├─ classes ─ class_memberships    (school structure)
               │            teacher_class_assignments
               ├─ courses ─ lessons ─ exercises  (curriculum)
               ├─ assignments ─ assignment_items ─ submissions ─ submission_runs
               ├─ progress_events / progress_daily_rollups / achievements /
               │  achievement_unlocks / competitions / competition_entries
               ├─ materials ─ files, material_chunks, ingestion_jobs
               ├─ ai_conversations ─ ai_messages ; ai_usage
               ├─ licenses ─ license_events ; subscriptions(stub) ; invoices(stub)
               └─ audit_logs, security_events, data_requests, system_settings
```

## 3. Enumerated Types

```sql
CREATE TYPE user_role       AS ENUM ('STUDENT','TEACHER','SCHOOL_ADMIN','PLATFORM_ADMIN');
CREATE TYPE org_status      AS ENUM ('ACTIVE','SUSPENDED','DELETED');
CREATE TYPE material_status AS ENUM ('PENDING_UPLOAD','UPLOADED','SCANNING','INFECTED',
                                     'PROCESSING','READY','FAILED','QUARANTINED');
CREATE TYPE visibility      AS ENUM ('ORG','CLASS','COURSE','PRIVATE');
CREATE TYPE submission_status AS ENUM ('IN_PROGRESS','SUBMITTED','GRADING',
                                       'PASSED','FAILED','LATE');
CREATE TYPE job_status      AS ENUM ('QUEUED','RUNNING','DONE','FAILED','CANCELLED');
CREATE TYPE severity        AS ENUM ('INFO','LOW','MEDIUM','HIGH','CRITICAL');
CREATE TYPE license_status  AS ENUM ('TRIAL','ACTIVE','EXPIRED','SUSPENDED');
CREATE TYPE ai_job_kind     AS ENUM ('TUTOR_CHAT','HINT','GRADE_EXPLAIN','EMBEDDING','SUMMARY');
```

## 4. Table Specifications

Notation: `PK` primary key, `FK` foreign key, `UQ` unique, `NN` not null.
Common columns on every table unless stated: `id uuid PK DEFAULT gen_uuid7()`,
`created_at timestamptz NN DEFAULT now()`, `updated_at timestamptz NN`.

### 4.1 Identity & Tenancy

**organizations**
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| name | text NN | school display name |
| slug | citext NN UQ | URL identifier |
| status | org_status NN | default ACTIVE |
| settings | jsonb NN default '{}' | locale, AI toggles, branding |
| deleted_at | timestamptz | soft delete |

**users**
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| organization_id | uuid FK→organizations NN | Full-product proposal; Phase 1 keeps users global and scopes access through `memberships` |
| email | citext NN UQ | global login handle |
| password_hash | text NN | Argon2id encoded string |
| full_name | text NN | minimal PII; no birth dates, no phone numbers |
| is_active | boolean NN default true | deactivation ≠ deletion |
| failed_login_count | int NN default 0 | reset on success |
| locked_until | timestamptz | brute-force lockout |
| last_login_at | timestamptz | |
| must_change_password | boolean NN default false | forced resets |
| deleted_at | timestamptz | GDPR anonymization target |

CHECK: `(organization_id IS NOT NULL) OR (platform admin role exists)` — enforced
via trigger or by never creating org-less users without PLATFORM_ADMIN role row.

**user_org_roles**
| column | type | notes |
|---|---|---|
| user_id | uuid FK→users NN | composite PK (user_id, role) |
| role | user_role NN | multiple roles allowed (teacher+admin) |

**sessions**
| column | type | notes |
|---|---|---|
| id | uuid PK | |
| organization_id | uuid FK→organizations NN | copied from the authenticated membership to establish RLS context |
| user_id | uuid FK NN | |
| token_hash | bytea NN UQ | SHA-256 of opaque token; raw token never stored |
| pending_mfa | boolean NN default false | elevated after TOTP verify |
| amr | text[] NN | auth methods used `{pwd}` / `{pwd,totp}` |
| ip inet, user_agent text | | device/session list UI |
| expires_at | timestamptz NN | absolute expiry |
| idle_expires_at | timestamptz NN | sliding, refreshed on use |
| revoked_at | timestamptz | logout/admin revoke |

Index: `(user_id) WHERE revoked_at IS NULL`; cleanup job deletes expired.

The current browser session also carries an HttpOnly organization selector.
It establishes the RLS context for the initial session lookup, but it is not a
trusted claim: the opaque token and organization must match the same row.

**mfa_factors**
| column | type | notes |
|---|---|---|
| user_id | uuid FK NN PK | one TOTP factor per user (v1) |
| secret_ciphertext | bytea NN | AES-256-GCM, key from env/KMS, key_version int |
| recovery_codes | jsonb NN | array of Argon2id hashes, single-use |
| confirmed_at | timestamptz | |

### 4.2 School Structure

**classes** — `id, organization_id FK NN, name text NN, academic_year text NN
(e.g. '2026/2027'), homeroom_teacher_id FK→users NULL, archived_at timestamptz`.
UQ `(organization_id, name, academic_year)`.

**class_memberships** — `class_id FK NN, student_id FK→users NN`,
composite PK, CHECK student has STUDENT role (trigger). Index `(student_id)`.

**teacher_class_assignments** — `teacher_id FK NN, class_id FK NN, can_edit boolean NN default true`.
Composite PK. A teacher sees analytics only for assigned classes (or if SCHOOL_ADMIN).

### 4.3 Curriculum

**courses** — `id, organization_id NN, title NN, subject text, description text,
created_by FK→users NN, visibility visibility NN default 'ORG', status draft/published/archived`.

**course_class_assignments** — `course_id FK NN, class_id FK NN`, composite PK.

**lessons** — `id, course_id FK NN, organization_id NN, position int NN,
title NN, content jsonb NN` (structured blocks: markdown, code samples, quizzes),
`estimated_minutes int`.

**exercises**
| column | type | notes |
|---|---|---|
| id, organization_id, lesson_id FK nullable | | standalone exercises allowed |
| title, instructions_md | text NN | |
| exercise_type | text NN | `write_code \| fix_bug \| predict_output \| quiz` |
| language | text NN | `python` v1 |
| starter_code | text | pre-filled editor content |
| solution_code | text NN | teacher-only read path |
| tests | jsonb NN | autograder test cases (see OPERATIONS sandbox limits) |
| hints | jsonb NN | ordered progressive hint ladder (text or prompt fragments) |
| difficulty | smallint NN CHECK 1..5 | |
| max_attempts | int NN default 10 | 0 = unlimited |
| reveal_solution_policy | text NN | `never \| after_attempts:N \| teacher_toggle` |

### 4.4 Assignments & Submissions

**assignments** — `id, organization_id NN, class_id FK NN, course_id FK nullable,
title NN, instructions_md, opens_at, due_at, created_by FK NN, late_policy text NN default 'ACCEPT_LATE'`.

**assignment_items** — `assignment_id FK NN, exercise_id FK NN, position int NN,
points numeric(6,2) NN default 1`. Composite UQ `(assignment_id, exercise_id)`.

**submissions**
| column | type | notes |
|---|---|---|
| id, organization_id NN | | |
| assignment_item_id | FK NN | |
| student_id | FK→users NN | |
| attempt_no | int NN | |
| code | text NN | size-capped at API layer (≤64 KB) |
| language | text NN | |
| status | submission_status NN | |
| score | numeric(6,2) | |
| feedback | jsonb | per-test results summary (safe excerpts only) |
| submitted_at | timestamptz NN | |

UQ `(assignment_item_id, student_id, attempt_no)`; index `(student_id, submitted_at DESC)`.

**notifications** — private in-app delivery records for the implemented learning
workflow: `id, organization_id, recipient_membership_id, type, title, body,
related_entity_type, related_entity_id, dedupe_key, created_at, read_at`.
The unique key `(organization_id, recipient_membership_id, dedupe_key)` makes
domain-event retries idempotent. RLS requires both `app.org_id` and the
server-derived `app.membership_id` for reads and updates; the API exposes no
client-controlled notification creation endpoint.

**member_activation_tokens** — organization-bound, one-time activation state:
`id, organization_id, user_id, token_hash, expires_at, used_at,
created_by_user_id, created_at`. Only the SHA-256 token digest is stored. The
table is tenant-owned, has forced RLS and uses composite membership foreign keys
for both the recipient and issuing actor. Migration `0007_admin_member_lifecycle`
also adds `activated_at` / `deactivated_at` to memberships and indexes the common
organization/role/active member-list predicate.

**submission_runs** — `id, submission_id FK NN, organization_id NN, runner_image text NN,
exit_code int, duration_ms int, timed_out bool, results jsonb NN (per-test),
created_at`. Immutable grading evidence.

### 4.5 Progress, Gamification, Competitions

**progress_events** (append-only)
`id, organization_id NN, student_id FK NN, event_type text NN
(EXERCISE_PASSED, EXERCISE_ATTEMPTED, LESSON_COMPLETED, HINT_USED, SOLUTION_REVEALED,
AI_MESSAGE_SENT, STREAK_DAY, COMPETITION_POINTS), payload jsonb NN, occurred_at timestamptz NN`.
BRIN index on `occurred_at`; btree `(organization_id, student_id, occurred_at DESC)`.
Monthly range partitions from launch (cheap to add now, painful later).

**progress_daily_rollups** — `organization_id, student_id, day date,
exercises_passed int, attempts int, hints_used int, ai_messages int, minutes_estimated int`
— PK `(student_id, day)`; rebuilt incrementally by ARQ job; powers dashboards
without scanning events.

**achievements** — `id, organization_id NN, code text NN, title_cs text NN,
description_cs, criteria jsonb NN`. UQ `(organization_id, code)`.
**achievement_unlocks** — `achievement_id FK NN, student_id FK NN, unlocked_at`,
composite PK.

**competitions** — `id, organization_id NN, scope text NN ('CLASS'|'ORG'),
class_id FK NULL (when scope=CLASS), title NN, starts_at NN, ends_at NN,
scoring_config jsonb NN, created_by FK NN, status`.
**competition_entries** — `competition_id FK NN, student_id FK NN, points int NN default 0,
updated_at`; PK composite. Leaderboard served from Redis ZSET, rebuilt on write.

### 4.6 Materials, Files, RAG

**files**
| column | type | notes |
|---|---|---|
| id, organization_id NN | | |
| storage_key | text NN UQ | `{org_id}/{file_id}/{uuid}.{ext}` — never user input |
| bucket | text NN | |
| size_bytes bigint NN CHECK ≤ limit | | |
| sha256 | bytea NN | dedupe + integrity |
| mime_detected | text NN | magic bytes, not client claim |
| original_filename | text NN | sanitized display copy only |
| scan_status | text NN | pending/clean/infected/error |
| scanned_at | timestamptz | |
| deleted_at | timestamptz | storage GC follows |

**materials**
| column | type | notes |
|---|---|---|
| id, organization_id NN | | |
| uploaded_by | FK→users NN (TEACHER+) | |
| file_id | FK→files NN | |
| title | text NN | |
| description | text | |
| visibility | visibility NN | ORG / CLASS(class_ids[]) / COURSE(course_id) |
| scope_class_ids | uuid[] | used when visibility='CLASS' |
| scope_course_id | FK | used when visibility='COURSE' |
| status | material_status NN | pipeline state machine |
| error_detail | text | surfaced to uploading teacher only |

**material_chunks**
| column | type | notes |
|---|---|---|
| id, organization_id NN, material_id FK NN | | |
| chunk_index | int NN | |
| content | text NN | extracted chunk text |
| token_count | int NN | |
| embedding | vector(1024) NN | bge-m3 |
| tsv | tsvector NN | generated column: `to_tsvector('simple', content)` — Czech unaccent config evaluated in Phase 7 |

Indexes:
```sql
CREATE INDEX chunks_hnsw ON material_chunks
  USING hnsw (embedding vector_cosine_ops) WITH (m=16, ef_construction=64);
CREATE INDEX chunks_fts  ON material_chunks USING gin (tsv);
CREATE INDEX chunks_tenant ON material_chunks (organization_id, material_id);
```

**ingestion_jobs** — `id, organization_id NN, material_id FK NN, stage text NN,
status job_status NN, attempts int NN default 0, last_error text, started_at, finished_at`.
Observability + retry for the RAG pipeline.

### 4.7 AI

**ai_conversations** — `id, organization_id NN, student_id FK NN,
context_type text NN ('LESSON'|'EXERCISE'|'FREE'), context_id uuid NULL,
title text, message_count int NN default 0, last_message_at timestamptz`.
Index `(student_id, last_message_at DESC)`.

**ai_messages** — `id, conversation_id FK NN, organization_id NN, role text NN
('system'|'user'|'assistant'), content text NN, model text, tokens_in int,
tokens_out int, latency_ms int, filtered bool NN default false,
filter_reasons text[] , created_at`. Partitioned monthly (retention policy §7).

**ai_usage** (append-only metering)
`id, organization_id NN, user_id FK NN, kind ai_job_kind NN, tokens_in int NN,
tokens_out int NN, job_id text, created_at`.
Index `(organization_id, created_at DESC)`, `(user_id, created_at DESC)`.
Quota checks read Redis counters hydrated from this table.

### 4.8 Licensing & Billing

**licenses** — `id, organization_id FK NN, seats_total int NN CHECK >0,
seats_billed_basis text NN default 'ACTIVE_30D', valid_from date NN, valid_to date NN,
status license_status NN, features jsonb NN (AI quotas, competition flags),
notes text`. Multiple historical rows per org; current = `valid_from <= today <= valid_to AND status='ACTIVE'`.

**license_events** (append-only) — `id, license_id FK NN, organization_id NN,
event_type text NN (SEAT_THRESHOLD_CROSSED, OVER_SEAT, SUSPENDED, REACTIVATED,
ANOMALY_FLAGGED), detail jsonb, actor_id FK NULL, created_at`.

**subscriptions / invoices** — stub tables (org_id, external_ref, amount_cents,
currency 'CZK', period, status). Manual invoicing MVP; no payment-card data ever
touches our systems (Stripe/fakturoid integration post-pilot).

### 4.9 Governance

**audit_logs** (append-only, partitioned monthly)
`id, organization_id FK NULL (NULL = platform-level), actor_id FK NULL,
actor_role text, action text NN (dot.namespaced e.g. 'assignment.create'),
resource_type text NN, resource_id text, ip inet, user_agent text,
metadata jsonb NN, created_at NN`.
Indexes: `(created_at DESC)`, `(organization_id, created_at DESC)`,
`(actor_id, created_at DESC)`, GIN on metadata.
App role: INSERT+SELECT only.

**security_events** (append-only)
`id, organization_id FK NULL, severity severity NN, event_type text NN
(LOGIN_FAILED, LOGIN_LOCKOUT, MFA_FAILED, IDOR_BLOCKED, RATE_LIMITED,
UPLOAD_REJECTED, INJECTION_SUSPECTED, ANOMALY_LOGIN, LICENSE_ANOMALY),
actor_id FK NULL, ip inet, details jsonb NN, created_at NN`.
Alerting consumes HIGH/CRITICAL (see OPERATIONS §6).

**data_requests** (GDPR workflow)
`id, organization_id NN, subject_user_id FK NN, request_type text NN
('EXPORT'|'DELETE'|'RECTIFY'), requested_by FK NN, status text NN
('OPEN'|'IN_PROGRESS'|'COMPLETED'|'REJECTED'), legal_note text, due_at timestamptz NN,
completed_at`. Drives the export/delete tooling; never auto-deletes.

**system_settings** — `key text PK, value jsonb NN, updated_by FK, updated_at`.
Global platform configuration (feature flags, model defaults).

## 5. Indexing Strategy

- Every tenant query leads with `organization_id` — enforced by code review +
  `pg_stat_statements` review in staging; missing-index detection in CI perf smoke.
- Partial indexes for hot predicates: active sessions, non-deleted users,
  open assignments (`WHERE due_at > now()`).
- Descending composite indexes match dashboard sort orders.
- BRIN on append-only time series (events, audit) — tiny indexes, huge scans.
- HNSW + GIN as specified for retrieval; `ANALYZE` after bulk ingestion.

## 6. Row-Level Security & Database Roles

```sql
-- Roles
CREATE ROLE vepna_migrate LOGIN PASSWORD '…' BYPASSRLS;   -- alembic only
CREATE ROLE vepna_app     LOGIN PASSWORD '…';            -- API runtime, NOBYPASSRLS
CREATE ROLE vepna_retain  LOGIN PASSWORD '…';            -- retention/partition jobs

-- Example tenant policy (repeated for every tenant table)
ALTER TABLE submissions ENABLE ROW LEVEL SECURITY;
ALTER TABLE submissions FORCE ROW LEVEL SECURITY;         -- even owner obeys
CREATE POLICY tenant_isolation ON submissions
  USING      (organization_id = current_setting('app.org_id', true)::uuid)
  WITH CHECK (organization_id = current_setting('app.org_id', true)::uuid);

REVOKE UPDATE, DELETE ON audit_logs, security_events, progress_events, ai_usage FROM vepna_app;
```

Application contract:
1. Every request opens a transaction and first executes
   `SET LOCAL app.org_id = '<uuid>'` (and `app.membership_id` for private
   membership-scoped policies such as notifications).
2. Platform-admin cross-org operations run in an explicitly flagged transaction
   that sets `app.org_id` to the *target* org and writes an audit record — there
   is no "see everything" mode.
3. Connection pooling (PgBouncer, transaction mode at S2+) is compatible because
   `SET LOCAL` is transaction-scoped.

Layered enforcement (defense in depth):
| Layer | Mechanism | Catches |
|---|---|---|
| L1 App scoping | repositories filter by actor's org; policy module authorizes object access | business-logic IDOR |
| L2 PostgreSQL RLS | `SET LOCAL` + policies | app bugs, SQL injection exfiltration across tenants |
| L3 Adversarial tests | generated cross-tenant matrix (SECURITY §6.4) | regressions of L1/L2 |

RLS deliberately enforces *tenant* isolation; finer-grained rules (a student may
read only their own submissions) live in L1 where they can express rich logic,
and are covered exhaustively by the authorization-matrix tests.

## 7. Partitioning & Retention

| Table | Strategy | Retention (initial; lawyer to confirm) |
|---|---|---|
| progress_events | monthly ranges | 24 months, then aggregate-only |
| ai_messages | monthly ranges | 90 days full text → aggregated stats only |
| audit_logs | monthly ranges | 3 years |
| security_events | none initially | 1 year |
| ai_usage | none initially | 24 months (billing relevance) |
| sessions | none | purge expired daily |

Partition management automated via pg_partman-style cron job (custom, small).
Deleting a partition = instant, cheap retention enforcement.

## 8. Data Lifecycle (GDPR hooks)

- **Export**: `data_requests` → ARQ job assembles JSON bundle (profile, submissions,
  progress, own AI conversations) → signed download link, logged in audit.
- **Delete/anonymize**: students are anonymized, not hard-deleted mid-term:
  PII columns nulled/replaced (`full_name→'Anonymizovaný žák'`, email→`deleted+{id}@anonym`),
  submissions retained pseudonymized for class statistics integrity; materials
  authored by them removed. Hard-delete option for full erasure requests —
  tradeoff (loses cohort stats) documented per request.
- **School exit**: org deletion exports full archive to school (data ownership),
  then cascades per contractual retention schedule.
- Deletion design reviewed against Czech law by counsel before pilot (ROADMAP risk R9).

## 9. Seed & Test Data

Deterministic factories (Python) generate: 3 organizations, users for every role
combination, classes with memberships, courses/lessons/exercises incl. hint
ladders, submissions across statuses, materials in every pipeline state,
12 months of progress events for realistic analytics. Used by dev seeds,
integration tests, load tests (scaled up), and E2E.
