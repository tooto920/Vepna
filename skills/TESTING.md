# Vepna Testing Skill

Never claim a feature is complete without running the relevant gates.

Backend where affected:
- Ruff lint
- Ruff format check
- strict mypy
- pytest
- pip check

Frontend where affected:
- ESLint
- TypeScript
- Vitest
- Next.js production build

Database:
- verify exactly one Alembic head
- verify upgrade path
- generate offline SQL where current workflow supports it

Integration:
- use real PostgreSQL and Redis tests where relevant
- use Playwright for important user workflows
- test authorization and tenant isolation adversarially

Security tests should include where applicable:
- guessed IDs
- cross-user access
- cross-role access
- cross-tenant access
- stale/revoked sessions
- CSRF failures
- invalid Origin
- invalid pagination/input bounds

Do not rerun expensive Ollama inference tests unless AI runtime/backend behavior changed.
If not rerun, report the result as PREVIOUSLY VERIFIED.

Final reporting labels:
- PASSED
- FAILED
- SKIPPED
- PREVIOUSLY VERIFIED

Never say a test ran if it did not.
