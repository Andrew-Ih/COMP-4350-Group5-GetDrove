"""The database engine for the service (#308)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_database_engine(url: str) -> AsyncEngine:
    """The engine the service and its commands use. ``hide_parameters``: SQLAlchemy puts a
    failed query's parameters in the error message, and an unexpected error is logged with
    its traceback. Accounts' queries carry students' emails and names, which must never be
    logged, so without this a database outage during signup would write them to the logs.
    The database driver's own error text can still quote a value."""
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
