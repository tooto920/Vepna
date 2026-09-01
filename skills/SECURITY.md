# Vepna Security Skill

Security is mandatory.

Never trust client-provided:
- organization_id
- membership_id
- role
- user_id
- ownership
- permissions

Preserve:
- PostgreSQL RLS
- server-derived tenant context
- opaque sessions
- CSRF protection
- Origin validation
- rate limiting
- authorization
- audit logging
- fail-closed production behavior

Rules:
- Cross-tenant IDs must not leak resource existence.
- Prefer 404-style safe denial where architecture expects it.
- Do not weaken security to make tests pass.
- Mutations must require the existing CSRF/auth protections.
- Security-sensitive actions should be audited.
- Prevent IDOR, privilege escalation, stale-session abuse, forged roles and guessed-ID access.
- Validate bounds on collections, pagination and user input.
- Never log secrets, passwords, session tokens, API keys or sensitive request bodies.
- Do not expose internal stack traces to users.
