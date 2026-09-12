# Vepna AI Tutor Skill

AI Tutor is optional infrastructure, not a dependency for the rest of Vepna.

Architecture:
- Use the existing AI provider abstraction.
- Ollama is the local provider.
- AI requests must use server-derived user and organization context.
- Client must not provide trusted identity or tenant fields.
- Preserve conversation persistence and tenant isolation.
- Preserve SSE streaming behavior where used.
- Preserve Redis quotas and concurrency controls.

Reliability:
- Core Vepna must keep working when AI is disabled or unavailable.
- Handle provider offline state cleanly.
- Enforce timeouts, context/output bounds and cancellation.
- Do not expose Ollama publicly.
- Prefer loopback/private network access.
- Do not download or switch models unnecessarily.

Security:
- AI conversations/messages must follow RLS.
- Foreign conversation IDs must not leak data.
- Quotas must be shared/enforced server-side.
- Do not allow prompts to bypass platform authorization.

UX:
- loading/streaming state
- stop
- retry
- copy
- code rendering
- offline/provider unavailable state
- assignment context
- long-message wrapping
- mobile usability

Do not present model output as guaranteed correct.
