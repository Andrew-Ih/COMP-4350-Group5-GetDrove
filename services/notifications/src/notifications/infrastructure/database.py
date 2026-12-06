"""The database engine for the service (#308)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_database_engine(url: str) -> AsyncEngine:
    """The engine the service uses. ``hide_parameters``: SQLAlchemy puts a failed query's
    parameters in the error message, and an unexpected error is logged with its traceback.
    Notifications' queries carry what students write in the trip chat and the text of their
    notifications, so without this a database outage would write them to the logs. The
    database driver's own error text can still quote a value."""
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
