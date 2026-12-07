from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest

from trips.adapters.share_tokens import HMACShareTokens
from trips.application.ports import ShareClaims
from trips.application.share_trip import ViewSharedTrip
from trips.domain.seat_request import RequestStatus
from trips.domain.sharing import ShareLinkExpiredError, ShareLinkNotFoundError
from trips.domain.trip_execution import PassengerStatus
from trips.domain.values import TripStatus

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
TOKENS = HMACShareTokens("test-secret")


def _claims(expires_in: timedelta = timedelta(hours=1)) -> ShareClaims:
    return ShareClaims(uuid4(), uuid4(), NOW + expires_in)


def test_a_token_round_trips() -> None:
    claims = _claims()
    assert TOKENS.read(TOKENS.issue(claims)) == claims


def test_a_changed_token_is_refused() -> None:
    body, _, signature = TOKENS.issue(_claims()).partition(".")
    assert TOKENS.read(f"{body}x.{signature}") is None
    assert HMACShareTokens("other-secret").read(f"{body}.{signature}") is None


@pytest.mark.parametrize("token", ["", "abc", "a.b", "é.é", "." * 20])
def test_garbage_is_refused(token: str) -> None:
    assert TOKENS.read(token) is None


class _Trips:
    def __init__(self, trip: SimpleNamespace | None) -> None:
        self.trip = trip

    async def get(self, trip_id):  # type: ignore[no-untyped-def]
        return self.trip


class _Requests:
    def __init__(self, request: SimpleNamespace | None) -> None:
        self.request = request

    async def get(self, request_id):  # type: ignore[no-untyped-def]
        return self.request


class _Roster:
    def __init__(self, passengers: list[SimpleNamespace]) -> None:
        self.passengers_list = passengers

    async def passengers(self, trip_id):  # type: ignore[no-untyped-def]
        return self.passengers_list


def _setup(
    *,
    trip_status: TripStatus = TripStatus.SCHEDULED,
    request_status: RequestStatus = RequestStatus.ACCEPTED,
    marked: PassengerStatus | None = None,
    expires_in: timedelta = timedelta(hours=1),
) -> tuple[ViewSharedTrip, str]:
    claims = _claims(expires_in)
    trip = SimpleNamespace(id=claims.trip_id, status=trip_status)
    request = SimpleNamespace(id=claims.request_id, trip_id=trip.id, status=request_status)
    roster = [] if marked is None else [SimpleNamespace(request_id=request.id, status=marked)]
    view = ViewSharedTrip(
        _Trips(trip),
        _Requests(request),
        _Roster(roster),
        TOKENS,
        lambda: NOW,  # type: ignore[arg-type]
    )
    return view, TOKENS.issue(claims)


async def test_an_active_trip_opens() -> None:
    view, token = _setup(trip_status=TripStatus.IN_PROGRESS, marked=PassengerStatus.PICKED_UP)
    assert (await view.load(token)).trip.status is TripStatus.IN_PROGRESS


@pytest.mark.parametrize(
    "kwargs",
    [
        {"trip_status": TripStatus.COMPLETED},
        {"trip_status": TripStatus.CANCELLED},
        {"request_status": RequestStatus.CANCELLED},
        {"request_status": RequestStatus.DECLINED},
        {"trip_status": TripStatus.IN_PROGRESS, "marked": PassengerStatus.NO_SHOW},
        {"expires_in": timedelta(seconds=-1)},
    ],
)
async def test_an_ended_trip_is_410(kwargs: dict[str, object]) -> None:
    view, token = _setup(**kwargs)  # type: ignore[arg-type]
    with pytest.raises(ShareLinkExpiredError):
        await view.load(token)


async def test_a_forged_link_is_404() -> None:
    view, _ = _setup()
    with pytest.raises(ShareLinkNotFoundError):
        await view.load("not-a-real-token-at-all")
