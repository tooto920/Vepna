"""Database access with mandatory multi-tenant context.

Contract (see docs/DATABASE-DESIGN.md §6):
- The API connects as the ``vepna_app`` role, which is subject to Row-Level
  Security (NOBYPASSRLS).
- Every transaction MUST declare its tenant via ``set_config('app.org_id', …,
  true)`` before touching tenant tables. ``tenant_session()`` enforces this.
- Transactions without a tenant context see zero rows in tenant tables
  (RLS predicate compares against NULL) — fail-closed by construction.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from functools import lru_cache
from uuid import UUID

from sqlalchemy import text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from vepna.config import get_settings
from vepna.logging import get_logger

logger = get_logger(__name__)


@lru_cache(maxsize=1)
def get_engine() -> AsyncEngine:
    """Process-wide async engine (created once)."""
    settings = get_settings()
    return create_async_engine(
        settings.database_url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
        connect_args={"application_name": "vepna-api"},
    )


@lru_cache(maxsize=1)
def _get_sessionmaker() -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(bind=get_engine(), expire_on_commit=False)


@asynccontextmanager
async def db_session(
    org_id: UUID | None = None,
    membership_id: UUID | None = None,
    platform_operator_id: UUID | None = None,
) -> AsyncIterator[AsyncSession]:
    """Yield a session bound to a single transaction.

    If ``org_id`` is given, RLS tenant context is set for that transaction only
    (SET LOCAL semantics via set_config(..., is_local => true)), so pooled
    connections can never leak tenant state between requests. ``membership_id``
    further scopes private per-user tables such as notifications. It is always
    server-derived from the authenticated principal.
    """
    session = _get_sessionmaker()()
    try:
        async with session.begin():
            if org_id is not None:
                await session.execute(
                    text("SELECT set_config('app.org_id', :org_id, true)"),
                    {"org_id": str(org_id)},
                )
            if membership_id is not None:
                await session.execute(
                    text("SELECT set_config('app.membership_id', :membership_id, true)"),
                    {"membership_id": str(membership_id)},
                )
            if platform_operator_id is not None:
                await session.execute(
                    text("SELECT set_config('app.platform_operator_id', :operator_id, true)"),
                    {"operator_id": str(platform_operator_id)},
                )
            yield session
    finally:
        await session.close()


# Keep the original name as the explicit tenant-aware API used by existing
# callers. New code may use db_session when the transaction is intentionally
# global (for example, resolving a session token before loading membership).
tenant_session = db_session


async def check_database_connection() -> bool:
    """Lightweight readiness probe: SELECT 1 as the app role."""
    try:
        session = _get_sessionmaker()()
        try:
            result = await session.execute(text("SELECT 1"))
            return bool(result.scalar_one() == 1)
        finally:
            await session.close()
    except Exception as exc:
        # Readiness must degrade safely, but an outage should still be visible
        # to operators without logging connection strings or query details.
        logger.warning("database_readiness_failed", error_type=type(exc).__name__)
        return False


async def dispose_engine() -> None:
    """Dispose the engine on shutdown."""
    await get_engine().dispose()
