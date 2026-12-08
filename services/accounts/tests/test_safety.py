"""Safety rules and API privacy against the merged contract."""

from datetime import timedelta
from uuid import uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from accounts.adapters.api.dependencies import get_clock, get_unit_of_work
from accounts.application.safety import BlockUser, ReportUser, UnblockUser
from accounts.domain.email import Email
from accounts.domain.errors import UserNotFoundError
from accounts.domain.safety import CannotBlockSelfError, CannotReportSelfError
from accounts.domain.user import User
from accounts.infrastructure.main import create_app
from accounts.testing import FakeClock, FakeUnitOfWork
from common_security.testing import TestAuth
from events.catalog import UserBlocked


@pytest.fixture
async def context():
    uow, clock = FakeUnitOfWork(), FakeClock()
    people = [
        User.register(Email.parse(f"safe{i}@myumanitoba.ca"), "hash", f"Person{i}", "Test")
        for i in range(3)
    ]
    for p in people:
        await uow.users.add(p)
    return uow, clock, [p.id for p in people]


async def test_blocks_are_idempotent_directional_and_reblocking_publishes(context):
    uow, clock, (a, b, c) = context
    block = BlockUser(uow, clock)
    await block(a, b)
    clock.current += timedelta(seconds=1)
    await block(a, b)
    assert len(uow.events.published) == 1
    event = uow.events.published[0]
    assert isinstance(event, UserBlocked) and (event.blocker_id, event.blocked_id) == (a, b)
    await block(b, a)
    await block(a, c)
    assert await uow.safety.related(a) == sorted([b, c])
    assert [p.user_id for p in await uow.safety.outgoing(a)] == [c, b]
    await UnblockUser(uow)(a, b)
    await UnblockUser(uow)(a, b)
    assert await uow.safety.related(a) == sorted([b, c])
    assert [p.user_id for p in await uow.safety.outgoing(a)] == [c]
    await block(a, b)
    assert len(uow.events.published) == 4


async def test_self_actions_and_unknown_targets_are_rejected(context):
    uow, clock, (a, _, _) = context
    with pytest.raises(CannotBlockSelfError):
        await BlockUser(uow, clock)(a, a)
    with pytest.raises(CannotReportSelfError):
        await ReportUser(uow, clock)(a, a, "other", None, None)
    for call in [
        BlockUser(uow, clock)(a, uuid4()),
        UnblockUser(uow)(a, uuid4()),
        ReportUser(uow, clock)(a, uuid4(), "other", None, None),
    ]:
        with pytest.raises(UserNotFoundError):
            await call
    assert not uow.committed and not uow.events.published


async def test_report_receipts_and_privacy(context):
    uow, clock, (a, b, _) = context
    app, auth = create_app(), TestAuth()
    auth.install(app)
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    app.dependency_overrides[get_clock] = lambda: clock
    trip = uuid4()
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        body = {
            "userId": str(b),
            "reason": "harassment",
            "tripId": str(trip),
            "details": " private ",
        }
        headers = auth.headers(user_id=a)
        first = await client.post("/reports", json=body, headers=headers)
        second = await client.post("/reports", json=body, headers=headers)
        assert first.status_code == second.status_code == 201
        assert set(first.json()) == {"id", "createdAt"}
        assert first.json()["id"] != second.json()["id"]
        assert len(uow.safety.reports) == 2
        assert uow.safety.reports[0].trip_id == trip
        assert uow.safety.reports[0].details == "private"
        assert not uow.events.published
        assert (await client.get("/reports", headers=auth.headers(user_id=b))).status_code == 405
        assert (
            await client.get("/reports/" + first.json()["id"], headers=auth.headers(user_id=b))
        ).status_code == 404
        assert (await client.get("/blocks", headers=auth.headers(user_id=b))).json() == {
            "items": []
        }
        assert (await client.put(f"/blocks/{b}", headers=headers)).status_code == 204
        lookup = await client.get(f"/internal/blocks?userId={b}")
        assert lookup.json() == {"userId": str(b), "blockedUserIds": [str(a)]}
        assert (await client.delete(f"/blocks/{b}", headers=headers)).status_code == 204
        assert (await client.get(f"/internal/blocks?userId={a}")).json()["blockedUserIds"] == []
    await app.state.engine.dispose()


@pytest.mark.parametrize("action", ["block", "unblock", "report"])
async def test_api_unknown_user_and_self_errors(context, action):
    uow, clock, (a, _, _) = context
    app, auth = create_app(), TestAuth()
    auth.install(app)
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    app.dependency_overrides[get_clock] = lambda: clock
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        headers = auth.headers(user_id=a)

        async def request(target):
            if action == "report":
                return await client.post(
                    "/reports", json={"userId": str(target), "reason": "other"}, headers=headers
                )
            return await client.request(
                "PUT" if action == "block" else "DELETE", f"/blocks/{target}", headers=headers
            )

        unknown = await request(uuid4())
        assert unknown.status_code == 404 and unknown.json()["code"] == "user_not_found"
        if action != "unblock":
            own = await request(a)
            assert own.status_code == 422
            assert own.json()["code"] == f"cannot_{action}_self"
    await app.state.engine.dispose()


@pytest.mark.parametrize(
    "extra", [{"reason": "rude"}, {"details": "x" * 1001}, {"tripId": "invalid"}]
)
async def test_report_rejects_invalid_fields(context, extra):
    uow, clock, (a, b, _) = context
    app, auth = create_app(), TestAuth()
    auth.install(app)
    app.dependency_overrides[get_unit_of_work] = lambda: uow
    app.dependency_overrides[get_clock] = lambda: clock
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        response = await client.post(
            "/reports",
            json={"userId": str(b), "reason": "other", **extra},
            headers=auth.headers(user_id=a),
        )
        assert response.status_code == 422
        assert not uow.safety.reports
    await app.state.engine.dispose()
