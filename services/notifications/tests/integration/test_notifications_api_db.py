"""The notification bell's endpoints (#147) on a real PostgreSQL: the real
``NotificationBell`` dependency, its sessions and transactions, end to end (#437). The API
tests in ``tests/test_notifications_api.py`` use a fake bell, so these are what run the
real wiring."""

from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from common_security.testing import TestAuth
from notifications.adapters.persistence.notification_store import SQLAlchemyNotificationStore
from notifications.domain.notifications import Notification, NotificationType
from notifications.infrastructure.main import create_app

NOW = datetime(2026, 11, 14, 12, 0, tzinfo=UTC)


def notification(user_id: UUID, minutes_ago: int = 0) -> Notification:
    return Notification(
        user_id=user_id,
        type=NotificationType.TRIP_CANCELLED,
        title="Trip cancelled",
        body="Maya cancelled Monday's trip to campus.",
        created_at=NOW - timedelta(minutes=minutes_ago),
        trip_id=uuid4(),
    )


@pytest.fixture
def auth() -> TestAuth:
    return TestAuth()


@pytest.fixture
async def client(auth: TestAuth, session: AsyncSession) -> AsyncIterator[AsyncClient]:
    app = create_app()
    auth.install(app)
    app.state.sessions = async_sessionmaker(session.bind, expire_on_commit=False)
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test", headers=auth.headers()
    ) as client:
        yield client


async def save(session: AsyncSession, *items: Notification) -> None:
    async with session.begin():
        for item in items:
            await SQLAlchemyNotificationStore(session).add(item)


async def test_the_bell_lists_only_my_notifications_newest_first(
    client: AsyncClient, auth: TestAuth, session: AsyncSession
) -> None:
    older, newer = notification(auth.user_id, 5), notification(auth.user_id)
    await save(session, older, newer, notification(uuid4()))  # the last one is someone else's

    body = (await client.get("/")).json()

    assert [item["id"] for item in body["items"]] == [str(newer.id), str(older.id)]
    assert body["unreadCount"] == 2


async def test_marking_one_read_is_saved(
    client: AsyncClient, auth: TestAuth, session: AsyncSession
) -> None:
    first, second = notification(auth.user_id, 1), notification(auth.user_id)
    await save(session, first, second)

    response = await client.post(f"/{first.id}/read")
    body = (await client.get("/")).json()

    assert response.status_code == 204
    assert body["unreadCount"] == 1
    read = {item["id"]: item["readAt"] for item in body["items"]}
    assert read[str(first.id)] is not None
    assert read[str(second.id)] is None


async def test_someone_elses_notification_is_404_and_stays_unread(
    client: AsyncClient, session: AsyncSession
) -> None:
    someone = uuid4()
    theirs = notification(someone)
    await save(session, theirs)

    response = await client.post(f"/{theirs.id}/read")

    assert response.status_code == 404
    assert response.json()["code"] == "notification_not_found"
    assert await SQLAlchemyNotificationStore(session).unread_count(someone) == 1


async def test_marking_all_read_is_saved_and_leaves_others_alone(
    client: AsyncClient, auth: TestAuth, session: AsyncSession
) -> None:
    someone = uuid4()
    await save(
        session, notification(auth.user_id, 1), notification(auth.user_id), notification(someone)
    )

    response = await client.post("/read-all")

    assert response.status_code == 204
    assert (await client.get("/")).json()["unreadCount"] == 0
    assert await SQLAlchemyNotificationStore(session).unread_count(someone) == 1
