# School member lifecycle

Vepna's controlled-beta administration flow is organization-scoped and uses
the existing `users` + `memberships` identity model. The current Alembic head
is `0010_operations_hq_webauthn`.

## Lifecycle

- **Provisioned** — the membership is enabled, but an invitation has not yet
  been accepted by the configured transport. The API issues a random 256-bit
  one-time token, stores only its SHA-256 digest, binds it to the organization
  and expires it after 48 hours by default.
- **Invitation sent** — the configured transport accepted the message. This is
  not a claim that the destination mailbox delivered or opened it.
- **Invitation expired** — the latest unused invitation passed its expiry.
- **Invitation revoked** — the latest unused invitation was explicitly revoked.
- **Active** — the user and membership are active and the membership has an
  activation timestamp.
- **Deactivated** — only the membership in the current organization is disabled.
  Its sessions are revoked and class/teacher assignments are removed in the
  same transaction. Historical submissions, reviews, courses and audit records
  remain intact.
- **Reactivated** — sign-in is restored, but removed class access is not restored
  implicitly. A school admin must grant it again.

Role changes are limited to `STUDENT` and `TEACHER`. They revoke sessions and
clear existing class assignments, because permissions must be deliberately
re-established for the new role. School-admin memberships, the current actor,
organization identity and role authority cannot be altered through these APIs.

## Provisioning and invitation delivery

The API sends the invitation through the vendor-neutral transactional-email
boundary. Resend revokes every older outstanding token before issuing a new one;
revoke makes the current link unusable. Production responses never expose raw
tokens. A local-only preview can be enabled explicitly with
`VEPNA_EMAIL_DEV_TOKEN_PREVIEW=true`; it is rejected as a production mechanism.

The activation link keeps the token in the URL fragment so it is not sent in
the initial HTTP request, server access logs or Referrer headers. The browser
extracts it and calls the activation API. The user chooses their own password;
Vepna never creates, returns or emails a plaintext password.

The application records only `PENDING`, `ACCEPTED` or `FAILED`. `ACCEPTED`
means the configured SMTP transport accepted the message—not that it was
delivered. See `docs/TRANSACTIONAL-EMAIL-AND-RECOVERY.md`.

## Authorization and limits

- All organization, actor and role context comes from the authenticated session.
- Only `SCHOOL_ADMIN` can use `/admin/*` member operations.
- Students and teachers can edit only their own allowed account fields and
  sessions.
- Cross-tenant and guessed IDs fail without exposing the foreign record.
- Member and class bulk requests are transactional and limited to 50 unique IDs.
- Member listing is deterministic and paginated (default 50, maximum 200); the UI
  requests 30 rows at a time.
- CSV import is intentionally not implemented. Safe preview/apply semantics,
  strict row/file bounds and duplicate reporting should be designed before it is
  added.

## Session and audit behavior

Password changes require the current password, use the existing Argon2id path,
are rate-limited and revoke every other session in the current organization.
Users can inspect safe session metadata, revoke a session, revoke other sessions
or revoke all sessions. Raw tokens and hashes are never returned.

Provisioning, invitation acceptance/failure/revocation, activation completion,
role changes, lifecycle changes,
class assignment changes, session revocation, password changes and bounded bulk
operations write append-only organization audit events without activation tokens
or passwords.
