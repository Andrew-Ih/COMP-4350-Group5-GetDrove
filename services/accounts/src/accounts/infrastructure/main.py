"""Creates the FastAPI app for the accounts service.

To run it locally, see the service README.
"""

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import async_sessionmaker

from accounts.adapters.api import auth_router, drivers_router, health, safety_router
from accounts.adapters.document_storage import FileDocumentStorage
from accounts.adapters.persistence.tables import consumer as consumer_tables
from accounts.adapters.persistence.tables import outbox
from accounts.adapters.rating_events import register_rating_handlers
from accounts.adapters.reputation_events import register_reputation_handlers
from accounts.adapters.security.signing_key import load_signing_key
from accounts.infrastructure.database import create_database_engine
from accounts.infrastructure.settings import get_settings
from common_security.dependencies import install_security
from common_security.keys import StaticKeys
from common_web.app import install
from events import stream_name
from events.consumer import StreamConsumer
from events.outbox import OutboxRelay


def _log_consumer_failure(task: asyncio.Task[None]) -> None:
    if not task.cancelled() and task.exception() is not None:
        logging.getLogger(__name__).error(
            "Ratings event consumer stopped", exc_info=task.exception()
        )


def create_app() -> FastAPI:
    settings = get_settings()

    # One connection pool for the whole service; it only connects when first used.
    engine = create_database_engine(settings.database_url)
    sessions = async_sessionmaker(engine, expire_on_commit=False)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        # Sends saved events (outbox) to Redis for as long as the service runs.
        redis = Redis.from_url(settings.redis_url)
        relay = OutboxRelay(
            session_factory=sessions, redis=redis, table=outbox, producer="accounts"
        )
        consumer = StreamConsumer(
            redis=redis,
            session_factory=sessions,
            group="accounts",
            streams=[stream_name("trips")],
            tables=consumer_tables,
        )
        register_rating_handlers(consumer)
        register_reputation_handlers(consumer)
        stop = asyncio.Event()
        consumer_task = asyncio.create_task(consumer.run(stop))
        consumer_task.add_done_callback(_log_consumer_failure)
        relay_task = asyncio.create_task(relay.run(stop))
        try:
            yield
        finally:
            stop.set()
            consumer_task.cancel()
            # Observe both tasks before closing their shared resources, even if the
            # consumer already failed. Propagate that failure after cleanup.
            try:
                results = await asyncio.gather(consumer_task, relay_task, return_exceptions=True)
            finally:
                try:
                    await redis.aclose()
                finally:
                    await engine.dispose()
            for result in results:
                if isinstance(result, Exception):
                    raise result

    app = FastAPI(
        title="GetDrove accounts service",
        version="0.1.0",
        lifespan=lifespan,
    )
    install(app, service="accounts")
    app.state.engine = engine
    app.state.sessions = sessions
    app.state.documents = FileDocumentStorage(Path(settings.documents_dir))

    # Accounts signs tokens and checks its own tokens with the same key (no JWKS fetch).
    signing_key = load_signing_key(settings.jwt_private_key, environment=settings.environment)
    app.state.signing_key = signing_key
    install_security(app, keys=StaticKeys(signing_key.jwks()))

    app.include_router(health.router)
    app.include_router(safety_router.ratings_router)
    app.include_router(safety_router.blocks_router)
    app.include_router(safety_router.reports_router)
    app.include_router(safety_router.internal_blocks_router)
    app.include_router(auth_router.auth_router)
    app.include_router(auth_router.users_router)
    app.include_router(auth_router.keys_router)
    app.include_router(drivers_router.driver_router)
    app.include_router(drivers_router.admin_router)
    app.include_router(drivers_router.profiles_router)
    app.include_router(drivers_router.internal_router)
    return app


app = create_app()
