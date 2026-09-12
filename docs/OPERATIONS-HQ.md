# Vepna Operations HQ

Operations HQ (`/platform`) is an internal, least-privilege operational surface. It is not a
school administration role and it does not grant access to private educational content.

## Account and two-door model

An operator is a normal row in `users` plus an independently provisioned, immediately revocable
row in `platform_operators`. No `memberships.role` value grants platform access. An operator may
have no school membership at all: on the login page they leave the school identifier empty to
create a platform-only session. That session cannot enter tenant APIs.

Operations access requires two separate boundaries:

1. An opaque, server-side account session and a currently active `platform_operators` grant.
2. A recent password re-authentication, enabled platform TOTP, WebAuthn user verification with an
   active platform passkey, and a short-lived server-side elevation on that exact session.

Operational endpoints require the second boundary. `/platform/access` is the only intentionally
available pre-vault endpoint and returns only lock/proof state. Revocation or expiry is checked on
every request; the browser never supplies an organization, role, operator identity, or successful
proof flag.

## First passkey bootstrap

There is no “first visitor becomes admin” web route. A migration-role operator must explicitly
authorize one already provisioned operator before their first passkey can be registered:

```powershell
Set-Location apps/api
$env:MIGRATE_DATABASE_URL = (Get-Content ..\..\.env | Where-Object { $_ -like 'MIGRATE_DATABASE_URL=*' }).Split('=', 2)[1]
.venv\Scripts\python.exe scripts/authorize_platform_bootstrap.py --email operator@example.invalid --confirm AUTHORIZE-FIRST-VEPNA-PASSKEY
```

Use the actual pre-provisioned operator address; the example address is intentionally invalid.
The command refuses non-operators, inactive grants, existing active credentials, and every account
whose first bootstrap was already completed. It never creates an operator or exposes a secret.

The operator then signs in without a school identifier, re-enters their password, enables and
proves TOTP, and registers the first passkey. Successful registration atomically consumes bootstrap
eligibility and establishes a ten-minute vault elevation.

## WebAuthn configuration

The API uses standard WebAuthn challenge/response verification. Challenges contain 32 random
bytes, expire after five minutes by default, are bound to the operator and account session, and are
consumed once even when verification fails. Verification requires the configured RP ID, an exact
allowed Origin, authenticator user verification, the stored public key, and signature counter.
Only public credential material and bounded safe metadata are stored.

Localhost defaults are:

```dotenv
VEPNA_PLATFORM_WEBAUTHN_RP_ID=localhost
VEPNA_PLATFORM_WEBAUTHN_ORIGINS=["http://localhost:3000"]
```

Production must use the real HTTPS origin and its matching RP ID. Startup rejects localhost RP
IDs, HTTP origins, mismatched origins, and development access in production. Production WebAuthn
remains unverified until exercised on the actual HTTPS domain with representative authenticators.

## Credential lifecycle and recovery

An already trusted operator can add another passkey only during a live vault elevation. Credentials
can be renamed, individually revoked, or all other credentials can be revoked. Revoking the passkey
used by a session clears that session's platform elevation immediately. Private keys never reach
Vepna.

Loss of every trusted passkey is deliberately a manual operational boundary. TOTP recovery codes
alone cannot mint new platform trust, and there is no master-password bypass. Recovery requires an
authorized database/migration operator to verify the human operator through a separately approved
incident process, inspect the audit trail, and deliberately restore bootstrap state. The normal
bootstrap CLI refuses completed accounts so this exceptional action cannot happen accidentally.
The procedure must be recorded as a security incident/change before production use.

## Development and staging convenience

`VEPNA_PLATFORM_DEV_ACCESS` defaults to `false`. When explicitly enabled in `dev` or `staging`, it
replaces only the passkey possession step after valid password and enabled TOTP proof. The UI shows
`DEVELOPMENT ACCESS` and every use writes an audit event. It is never inferred from host, query
parameters, or client JavaScript. Production configuration validation refuses to start when it is
enabled. Keep it off for WebAuthn testing.

## Data, privacy, and infrastructure boundaries

Overview, user/organization metadata, account security state, safe session metadata, platform audit,
application-visible service status, AI provider metadata, and email transport-attempt metadata come
from bounded server queries. The UI does not fabricate monitoring values. Unknown signals are shown
as `NOT_CONFIGURED`, `NOT_AVAILABLE`, or `NOT_VERIFIED`.

Operations HQ does not display submissions, grades, lesson bodies, student AI prompts/responses,
passwords, session or CSRF tokens, credential public keys, TOTP secrets, or recovery codes. The web
client never connects directly to PostgreSQL, Redis, Ollama management ports, or the Docker socket.
Future external integrations must use audited OAuth or least-privilege scoped credentials held by a
server-side secret-management boundary.

## Verification boundary

Run the unit/static gates from `docs/LOCAL-DEVELOPMENT.md`. WebAuthn browser E2E requires a clean,
disposable seeded database because the test intentionally consumes first-device bootstrap and
revokes its virtual credential. Chromium DevTools' virtual authenticator is used; application auth,
CSRF, RLS, WebAuthn verification, persistence, and APIs remain real.
