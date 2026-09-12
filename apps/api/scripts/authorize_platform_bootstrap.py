"""Explicit out-of-band authorization for one operator's first passkey."""

from __future__ import annotations

import argparse
import asyncio
import os

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from vepna.models import PlatformAuditEvent, PlatformCredential, PlatformOperator, User

_CONFIRMATION = "AUTHORIZE-FIRST-VEPNA-PASSKEY"


async def _authorize(email: str) -> None:
    database_url = os.environ.get("MIGRATE_DATABASE_URL", "")
    if not database_url.startswith("postgresql+psycopg://"):
        raise RuntimeError("MIGRATE_DATABASE_URL must be the migration-role PostgreSQL URL")
    engine = create_async_engine(database_url)
    try:
        factory = async_sessionmaker(engine, expire_on_commit=False)
        async with factory.begin() as session:
            row = (
                await session.execute(
                    select(User, PlatformOperator)
                    .join(PlatformOperator, PlatformOperator.user_id == User.id)
                    .where(User.email == email.strip().lower())
                    .with_for_update()
                )
            ).one_or_none()
            if row is None:
                raise RuntimeError("No platform operator matches that email")
            _, operator = row
            active_credentials = int(
                await session.scalar(
                    select(func.count(PlatformCredential.id)).where(
                        PlatformCredential.user_id == operator.user_id,
                        PlatformCredential.revoked_at.is_(None),
                    )
                )
                or 0
            )
            if not operator.is_active or operator.revoked_at is not None:
                raise RuntimeError("The platform operator grant is inactive")
            if active_credentials or operator.bootstrap_completed_at is not None:
                raise RuntimeError(
                    "Bootstrap is unavailable after a credential has been established"
                )
            operator.bootstrap_allowed = True
            session.add(
                PlatformAuditEvent(
                    actor_user_id=operator.user_id,
                    action="platform.bootstrap_authorized_out_of_band",
                    target_type="platform_operator",
                    target_id=str(operator.user_id),
                    success=True,
                    event_metadata={"source": "migration_cli"},
                )
            )
    finally:
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--email", required=True)
    parser.add_argument("--confirm", required=True)
    args = parser.parse_args()
    if args.confirm != _CONFIRMATION:
        raise SystemExit(f"Refusing bootstrap: pass --confirm {_CONFIRMATION}")
    asyncio.run(_authorize(args.email))
    print("First-passkey bootstrap authorized for the selected operator.")


if __name__ == "__main__":
    main()
