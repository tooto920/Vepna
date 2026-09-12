# Platform Control security model

> Operations HQ now adds platform-only sessions, passkey possession and the two-door vault model.
> The authoritative setup, credential lifecycle and recovery runbook is
> [`OPERATIONS-HQ.md`](OPERATIONS-HQ.md). This document retains the account-control semantics.

`/platform` is Vepna's internal operational surface. It is deliberately
separate from `/admin`, which manages one school. A `SCHOOL_ADMIN` membership,
including a forged or legacy `PLATFORM_ADMIN` membership value, grants no
platform access.

## Authorization boundary

- Platform privilege is an independently provisioned row in
  `platform_operators`.
- The API can only ask the narrow `vepna_is_platform_operator(user_id)`
  predicate. The runtime role cannot enumerate or mutate operator grants.
- Every platform endpoint first validates an opaque server session, CSRF token
  (for mutations), Origin, and the independent operator grant. The session may
  be tenant-bound or a membership-free platform-only session. Tenant APIs still
  require a real active membership and reject platform-only sessions.
- Revoking the grant takes effect on the next request. There is no browser
  `platformAdmin` flag.
- Cross-tenant reads and writes use explicit platform RLS policies guarded by
  the active operator context. Ordinary tenant policies remain enabled and
  unchanged.

Network changes are audit/risk signals, not an authentication factor. Fixed IP
allowlisting is intentionally not required; it cannot replace passkey possession.

## Step-up authentication

Operational reads and high-risk actions require password + TOTP + passkey and
a short, server-side `platform_elevated_until` window on the exact session. The
window defaults to 10 minutes and is bounded to 5–30 minutes. Attempts are
rate-limited through the existing Redis-backed sensitive-action limiter and
success/failure is audited. Revoking the session immediately revokes elevation.

Platform operators can enroll interoperable TOTP only after fresh password
re-authentication. Enrollment remains pending until a valid first code is
proved. Secrets are encrypted with a Fernet key supplied through
`VEPNA_MFA_ENCRYPTION_KEY`; the key and plaintext secret never enter audit logs.
Accepted TOTP steps are persisted to prevent replay and tolerate only one clock
step of drift.

Enrollment creates ten random one-time recovery codes. Only hashes are stored;
the plaintext values are shown once and are never emailed. Regeneration
invalidates the previous set. Elevation or self-disable can use a current TOTP
or one recovery code. Disabling MFA requires fresh elevated authorization and
proof, then deletes the factor and all recovery codes. Cross-operator MFA reset
is intentionally not implemented because a safe recovery hierarchy is not yet
defined. Rotation of the encryption key requires a controlled decrypt/re-encrypt
runbook before changing the environment value.

## Account-state semantics

| State | Meaning |
| --- | --- |
| `ACTIVE` | Normal platform access subject to school memberships. |
| `SUSPENDED` | Temporary/global restriction, optionally expiring within 365 days. Sessions are revoked. |
| `BLOCKED` | Security/administrative restriction requiring step-up and explicit reactivation. Sessions are revoked. |
| `DEACTIVATED` | Long-lived global deactivation. Historical references remain. Sessions are revoked. |
| `DELETION_PENDING` | A controlled deletion request. Use is blocked, but no physical data deletion occurs. |

Account eligibility is checked by a narrow database predicate during login and
on every authenticated request. UI visibility is never the enforcement point.

`TERMINATE_MEMBERSHIP` deactivates one organization membership, removes current
class links and revokes sessions for that organization. Submissions, grades and
audit history are preserved.

Physical deletion is not implemented. Correct deletion requires a retention,
legal-basis and anonymization policy for educational and audit records. The
panel only creates `DELETION_PENDING` after typed target confirmation and
step-up authentication.

`REQUIRE_PASSWORD_RESET` marks an account for recovery, revokes its sessions and
sends a best-effort security notice. A subsequent correct-password login creates
no session and directs the user to the normal password-reset flow. The platform
never creates or displays a replacement plaintext password.

## Pending changes and bulk safety

The browser stages actions in an in-page `PENDING CHANGES` tray. Nothing is
written until the operator explicitly chooses **Použít změny**. The API accepts
at most 25 actions, rejects duplicate action/target pairs and unsupported field
combinations, authorizes every target, and executes the whole batch in one
database transaction. One invalid target rolls back the entire batch.

Every applied action writes an append-only `platform_audit_events` row. Audit
metadata contains action reasons and counts only; passwords, session tokens,
token hashes and CSRF values are never stored.

## Development provisioning

The deterministic development seed gives `admin@demo.vepna.local` a dedicated
platform-operator row in addition to its school-admin membership. This is a
development-only convenience and still proves the two grants are independent.
Production operator provisioning/revocation must remain an out-of-band,
audited operational procedure. The seed authorizes bootstrap only before that
account has ever established a credential; see `OPERATIONS-HQ.md`.
