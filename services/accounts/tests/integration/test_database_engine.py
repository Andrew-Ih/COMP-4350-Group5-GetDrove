"""The service's database engine keeps query parameters out of its errors (#308)."""

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from accounts.infrastructure.database import create_database_engine

# What Accounts' queries carry, and must never reach a log.
STUDENT = {"student": "ada.lovelace@myumanitoba.ca Ada Lovelace"}


async def test_the_service_engine_doesnt_list_query_parameters_in_errors(database_url: str) -> None:
    """SQLAlchemy normally adds a failed query's parameters to its error message, which
    the traceback of an unexpected error then logs; the service's engine doesn't."""
    query = text("SELECT CAST(:student AS integer)")

    plain = create_async_engine(database_url)
    service = create_database_engine(database_url)
    try:
        for engine, lists_them in ((plain, True), (service, False)):
            async with engine.connect() as connection:
                with pytest.raises(DBAPIError) as error:
                    await connection.execute(query, STUDENT)
            message = str(error.value)
            assert ("[parameters:" in message) is lists_them
            assert ("SQL parameters hidden" in message) is not lists_them
    finally:
        await plain.dispose()
        await service.dispose()
