# Vepna Architecture Skill

Vepna is a multi-tenant school coding/learning platform.

Core stack:
- Frontend: Next.js + TypeScript
- Backend: FastAPI + Python
- Database: PostgreSQL
- Cache/rate limiting: Redis
- Migrations: Alembic
- AI: Ollama/provider abstraction
- Containers: Docker / Docker Compose

Architecture rules:
- Reuse existing patterns and modules.
- Do not introduce parallel auth, tenancy, API clients, database layers, or duplicate systems.
- The local repository is the source of truth unless explicitly told otherwise.
- Inspect existing architecture before implementing.
- Prefer extending current abstractions over creating new ones.
- Keep frontend/backend contracts explicit and typed.
- Preserve migration history and ensure exactly one Alembic head.
- Do not replace PostgreSQL, FastAPI, Next.js, Redis, or the current auth system without explicit approval.
