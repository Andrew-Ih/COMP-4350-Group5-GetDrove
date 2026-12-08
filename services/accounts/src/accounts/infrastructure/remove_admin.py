"""Takes the admin role away from an account (#468): the opposite of make_admin.

Run it where Accounts runs:

    docker compose exec accounts python -m accounts.infrastructure.remove_admin ada@myumanitoba.ca

It refuses to remove the last admin, so the site always keeps one. The role is gone at
their next token refresh: a session that's already open keeps it until its access token
expires (up to 15 minutes). There's no endpoint for this on purpose, as for make_admin.
"""

import asyncio
import sys

from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.persistence.unit_of_work import SqlUnitOfWork
from accounts.application.admin import RemoveAdmin, RemovedAdmin
from accounts.infrastructure.database import create_database_engine
from accounts.infrastructure.settings import get_settings
from common_web import DomainError


async def remove_admin(email: str) -> RemovedAdmin:
    engine = create_database_engine(get_settings().database_url)
    try:
        uow = SqlUnitOfWork(async_sessionmaker(engine, expire_on_commit=False))
        return await RemoveAdmin(uow)(email)
    finally:
        await engine.dispose()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("Usage: python -m accounts.infrastructure.remove_admin <email>", file=sys.stderr)
        return 2
    try:
        result = asyncio.run(remove_admin(argv[0]))
    except DomainError as exc:  # not a UofM email, no such account, or the last admin
        print(f"No admin role was removed: {exc}", file=sys.stderr)
        return 1
    email = result.user.email.value
    if not result.removed:
        print(f"{email} isn't an admin, so nothing changed.")
        return 0
    print(
        f"{email} is no longer an admin. A session they already have open keeps the role "
        "until its access token expires (up to 15 minutes)."
    )
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
