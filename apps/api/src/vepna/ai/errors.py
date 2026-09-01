"""AI-layer domain errors.

These extend the global :class:`vepna.errors.VepnaError` hierarchy so the
existing error handlers map them to safe HTTP responses automatically
(SECURITY §6: clients get generic Czech messages; details stay server-side).

Design rule (ARCHITECTURE principle 5): provider failures degrade AI features
only — they must never surface as 500s or crash non-AI functionality.
"""

from vepna.errors import RateLimitError, VepnaError


class AiUnavailableError(VepnaError):
    """Provider unreachable, timed out, failed after bounded retries,
    circuit breaker open, or returned a malformed response."""

    status_code = 503
    public_message = "AI je dočasně nedostupné. Zkuste to prosím za chvíli."


class AiRateLimitedError(RateLimitError):
    """Upstream provider capacity/rate limit persisted beyond retries, or a
    local quota decision. Safe to surface as 429 with Retry-After semantics."""

    status_code = 429
    public_message = "AI je přetíženo. Zkuste to prosím za okamžik."


class AiQuotaExceededError(AiRateLimitedError):
    """A local user or organization allowance was exhausted."""

    public_message = "Limit používání AI byl vyčerpán. Zkuste to prosím později."


class AiModelUnavailableError(AiUnavailableError):
    """The provider is online but the configured model is not installed."""

    public_message = "AI model zatím není na serveru připravený. Obraťte se na správce školy."


class AiDisabledError(AiUnavailableError):
    """AI is intentionally disabled by deployment configuration."""

    public_message = "AI Tutor není v tomto prostředí zapnutý."
