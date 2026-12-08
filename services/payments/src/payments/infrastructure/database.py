"""The database engine for the service (#308)."""

from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine


def create_database_engine(url: str) -> AsyncEngine:
    """The engine the service uses. ``hide_parameters``: SQLAlchemy puts a failed query's
    parameters in the error message, and an unexpected error is logged with its traceback.
    Payments' queries carry Stripe customer and payment IDs and what each rider paid, so
    without this a database outage while charging would write them to the logs. The
    database driver's own error text can still quote a value."""
    return create_async_engine(url, pool_pre_ping=True, hide_parameters=True)
