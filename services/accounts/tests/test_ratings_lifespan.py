"""The ratings consumer is registered and all background resources close on failure."""

import asyncio
from unittest.mock import AsyncMock

import pytest

from accounts.infrastructure import main


async def test_consumer_failure_still_closes_background_resources(monkeypatch):
    stopped = asyncio.Event()
    redis = AsyncMock()
    monkeypatch.setattr(main.Redis, "from_url", lambda _: redis)

    async def failed_consumer(self, stop):
        raise RuntimeError("consumer startup failed")

    async def relay(self, stop):
        await stop.wait()
        stopped.set()

    monkeypatch.setattr(main.StreamConsumer, "run", failed_consumer)
    monkeypatch.setattr(main.OutboxRelay, "run", relay)
    app = main.create_app()
    dispose = AsyncMock(wraps=app.state.engine.dispose)

    async def close_engine(self):
        await dispose()

    monkeypatch.setattr(type(app.state.engine), "dispose", close_engine)
    with pytest.raises(RuntimeError, match="consumer startup failed"):
        async with app.router.lifespan_context(app):
            await asyncio.sleep(0)
    assert stopped.is_set()
    redis.aclose.assert_awaited_once()
    dispose.assert_awaited_once()
