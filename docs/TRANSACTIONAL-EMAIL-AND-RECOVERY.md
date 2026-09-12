# Transactional email and account recovery

Vepna routes invitation, password-reset and security-notice messages through a
small provider-neutral boundary. Business services do not import a vendor SDK.
The supported transports are `smtp`, deterministic in-memory test delivery and
an explicitly disabled provider. Production configuration rejects a disabled or
memory provider, a non-HTTPS public origin, SMTP without STARTTLS, or a missing
MFA encryption key.

## Data and delivery semantics

SMTP receives only the recipient address, Vepna/school identity, action text,
expiry and the one-time action link. Assignment content, progress, grades and AI
conversations are never included. Token plaintext exists only while building the
message; PostgreSQL stores SHA-256 digests. Vepna records transport acceptance or
failure and never labels a message `DELIVERED` without provider webhook evidence.
Security-notice failure cannot roll back an already completed password change.

Activation and reset links use URL fragments. The browser extracts the school
slug and token and submits them to the API, preventing the secret from appearing
in ordinary page requests and referrers. Tokens are purpose-specific, target-
bound, expiring, one-time and independently revoked. A successful password reset
uses Argon2id, invalidates every outstanding reset token and revokes all sessions
for the user before requiring a normal login.

Forgot-password always returns the same accepted response. Resolution happens in
background work and IP plus privacy-hashed account keys are rate-limited through
Redis. The public response does not reveal account, organization or transport
state.

Expired and consumed rows are harmless for correctness. Operators can run the
bounded cleanup command periodically:

```powershell
Set-Location apps/api
.venv\Scripts\python.exe scripts/cleanup_security_tokens.py
```

## Production configuration

Set the `VEPNA_EMAIL_*` values documented in `.env.example`, use a dedicated
transactional SMTP credential, an HTTPS `VEPNA_EMAIL_PUBLIC_ORIGIN`, and a stable
Fernet `VEPNA_MFA_ENCRYPTION_KEY` from a secret manager. Do not use Mailpit or
`*.vepna.local` outside development.

Before external delivery, the owning team must verify the sending domain and
configure SPF, provider DKIM signing and a DMARC policy. Use a monitored From
address and deliberate Reply-To policy. Credential rotation, bounce/complaint
handling and provider webhook authenticity remain deployment responsibilities;
no DNS state or external provider delivery is claimed by this repository.
