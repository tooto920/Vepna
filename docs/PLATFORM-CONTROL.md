# Platform Control security model

`/platform` is Vepna's internal operational surface. It is deliberately
separate from `/admin`, which manages one school. A `SCHOOL_ADMIN` membership,
including a forged or legacy `PLATFORM_ADMIN` membership value, grants no
platform access.

## Authorization boundary

- Platform privilege is an independently provisioned row in
  `platform_operators`.
- The API can only ask the narrow `vepna_is_platform_operator(user_id)`
  predicate. The runtime role cannot enumerate or mutate operator grants.
- Every platform endpoint first validates the normal opaque server session,
  tenant membership, CSRF token (for mutations), and Origin, then validates the
  independent operator grant.
- Revoking the grant takes effect on the next request. There is no browser
  `platformAdmin` flag.
- Cross-tenant reads and writes use explicit platform RLS policies guarded by
  the active operator context. Ordinary tenant policies remain enabled and
  unchanged.

Production should additionally place `/platform` behind private/VPN access or
an allowlisted reverse-proxy policy. This network boundary is intentionally not
hard-coded into the application because the current deployment infrastructure
does not yet provide a trustworthy source IP policy.

## Step-up authentication

Blocking, account deactivation, reactivation, membership termination and deletion requests
require the current password again. Successful re-authentication records a
short, server-side `platform_elevated_until` window on the exact session. The
window defaults to 10 minutes and is bounded to 5–30 minutes. Attempts are
rate-limited through the existing Redis-backed sensitive-action limiter and
success/failure is audited. Revoking the session immediately revokes elevation.

**PLATFORM MFA: NOT YET COMPLETE.** No TOTP secret, recovery code or misleading
MFA UI is generated. TOTP needs encrypted secret storage, recovery governance,
operator enrollment/revocation and audited break-glass procedures as one
complete future milestone.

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

Force-password-reset is also not implemented. Vepna currently has no safe,
production recovery delivery channel; the platform never creates or displays a
replacement plaintext password.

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
audited operational procedure.
