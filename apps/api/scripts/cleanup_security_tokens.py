"""Delete old security capabilities without affecting expiration correctness."""

from __future__ import annotations

import asyncio
import os
import sys
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_
from sqlalchemy.ext.asyncio import create_async_engine

from vepna.models import MemberActivationToken, PasswordResetToken


def configure_event_loop() -> None:
    """Use the event loop supported by Psycopg's async driver on Windows."""
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())


async def main() -> None:
    database_url = os.environ.get("MIGRATE_DATABASE_URL", "")
    if not database_url:
        raise RuntimeError("MIGRATE_DATABASE_URL is required")
    retention_days = int(os.environ.get("VEPNA_SECURITY_TOKEN_RETENTION_DAYS", "30"))
    if retention_days < 7 or retention_days > 365:
        raise RuntimeError("VEPNA_SECURITY_TOKEN_RETENTION_DAYS must be between 7 and 365")
    cutoff = datetime.now(UTC) - timedelta(days=retention_days)
    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.begin() as connection:
            activation = await connection.execute(
                delete(MemberActivationToken).where(
                    or_(
                        MemberActivationToken.expires_at < cutoff,
                        MemberActivationToken.used_at < cutoff,
                        MemberActivationToken.revoked_at < cutoff,
                    )
                )
            )
            reset = await connection.execute(
                delete(PasswordResetToken).where(
                    or_(
                        PasswordResetToken.expires_at < cutoff,
                        PasswordResetToken.used_at < cutoff,
                        PasswordResetToken.revoked_at < cutoff,
                    )
                )
            )
        print(
            "Security-token cleanup complete: "
            f"activation={activation.rowcount or 0}, reset={reset.rowcount or 0}"
        )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    configure_event_loop()
    asyncio.run(main())
