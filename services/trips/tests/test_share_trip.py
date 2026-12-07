from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from trips.adapters.share_tokens import HMACShareTokens
from trips.application.ports import PickupPlan, ShareClaims
from trips.application.share_trip import (
    LoadedShare,
    ShareTrip,
    ViewSharedTrip,
    enrich_shared_trip,
)
from trips.domain.errors import TripNotFoundError
from trips.domain.request_errors import AccountsUnavailableError
from trips.domain.seat_request import RequestStatus
from trips.domain.sharing import (
    SHARE_GRACE,
    NotAcceptedRiderError,
    ShareLinkExpiredError,
    ShareLinkNotFoundError,
    TripNotShareableError,
)
from trips.domain.trip_execution import PassengerStatus
from trips.domain.values import TripStatus

NOW = datetime(2026, 12, 7, 15, 0, tzinfo=UTC)
DEPARTURE = datetime(2026, 12, 7, 16, 0, tzinfo=UTC)
TOKENS = HMACShareTokens("test-secret-that-is-long-enough-to-use")


def _fake(obj: object) -> Any:
    """Lets a small stand-in be passed where a port is expected, without mypy complaints."""
    return obj


class _Trips:
    def __init__(self, trip: SimpleNamespace | None) -> None:
        self.trip = trip

    async def get(self, trip_id: UUID) -> Any:
        return self.trip


class _Requests:
    def __init__(self, request: SimpleNamespace | None) -> None:
        self.request = request

    async def get(self, request_id: UUID) -> Any:
        return self.request

    async def get_active_for_trip(self, trip_id: UUID, rider_id: UUID) -> Any:
        return self.request


class _Roster:
    def __init__(self, passengers: list[SimpleNamespace]) -> None:
        self.passengers_list = passengers

    async def passengers(self, trip_id: UUID) -> Any:
        return self.passengers_list


def _scenario(
    *,
    trip_status: TripStatus = TripStatus.SCHEDULED,
    request_status: RequestStatus = RequestStatus.ACCEPTED,
    marked: PassengerStatus | None = None,
    has_trip: bool = True,
    has_request: bool = True,
) -> tuple[ShareTrip, SimpleNamespace, SimpleNamespace]:
    trip = SimpleNamespace(id=uuid4(), status=trip_status, departure_at=DEPARTURE)
    request = SimpleNamespace(id=uuid4(), trip_id=trip.id, rider_id=uuid4(), status=request_status)
    roster = [] if marked is None else [SimpleNamespace(request_id=request.id, status=marked)]
    use_case = ShareTrip(
        _fake(_Trips(trip if has_trip else None)),
        _fake(_Requests(request if has_request else None)),
        _fake(_Roster(roster)),
        TOKENS,
    )
    return use_case, trip, request


# ------------------------------------------------------------------ ShareTrip.authorize


async def test_an_accepted_rider_gets_a_target() -> None:
    use_case, trip, request = _scenario()

    target = await use_case.authorize(trip.id, request.rider_id)

    assert target.trip is trip
    assert target.request is request


async def test_a_rider_marked_picked_up_can_still_share() -> None:
    use_case, trip, request = _scenario(
        trip_status=TripStatus.IN_PROGRESS, marked=PassengerStatus.PICKED_UP
    )

    assert (await use_case.authorize(trip.id, request.rider_id)).trip is trip


@pytest.mark.parametrize(
    "status", [RequestStatus.PENDING, RequestStatus.DECLINED, RequestStatus.CANCELLED]
)
async def test_a_rider_who_is_not_accepted_is_refused(status: RequestStatus) -> None:
    use_case, trip, request = _scenario(request_status=status)

    with pytest.raises(NotAcceptedRiderError):
        await use_case.authorize(trip.id, request.rider_id)


async def test_someone_with_no_request_is_refused() -> None:
    use_case, trip, _ = _scenario(has_request=False)

    with pytest.raises(NotAcceptedRiderError):
        await use_case.authorize(trip.id, uuid4())


async def test_a_rider_marked_no_show_is_refused() -> None:
    use_case, trip, request = _scenario(
        trip_status=TripStatus.IN_PROGRESS, marked=PassengerStatus.NO_SHOW
    )

    with pytest.raises(NotAcceptedRiderError):
        await use_case.authorize(trip.id, request.rider_id)


@pytest.mark.parametrize("status", [TripStatus.COMPLETED, TripStatus.CANCELLED])
async def test_an_ended_trip_cannot_be_shared(status: TripStatus) -> None:
    use_case, trip, request = _scenario(trip_status=status)

    with pytest.raises(TripNotShareableError):
        await use_case.authorize(trip.id, request.rider_id)


async def test_an_unknown_trip_is_not_found() -> None:
    use_case, _, request = _scenario(has_trip=False)

    with pytest.raises(TripNotFoundError):
        await use_case.authorize(uuid4(), request.rider_id)


# ------------------------------------------------------------------ ShareTrip.issue


async def test_the_link_ends_two_hours_after_planned_arrival() -> None:
    use_case, trip, request = _scenario()
    arrival = DEPARTURE + timedelta(minutes=40)
    target = await use_case.authorize(trip.id, request.rider_id)

    issued = use_case.issue(target, PickupPlan(stops=[], planned_arrival_at=arrival))

    assert issued.expires_at == arrival + SHARE_GRACE
    assert TOKENS.read(issued.token) == ShareClaims(trip.id, request.id, arrival + SHARE_GRACE)


async def test_without_a_plan_the_link_ends_two_hours_after_departure() -> None:
    """Also what happens when Routing is down: get_plan returns None."""
    use_case, trip, request = _scenario()
    target = await use_case.authorize(trip.id, request.rider_id)

    issued = use_case.issue(target, None)

    assert issued.expires_at == DEPARTURE + SHARE_GRACE
    assert TOKENS.read(issued.token) == ShareClaims(trip.id, request.id, DEPARTURE + SHARE_GRACE)


# ------------------------------------------------------------------ tokens


def _claims(expires_in: timedelta = timedelta(hours=1)) -> ShareClaims:
    return ShareClaims(uuid4(), uuid4(), NOW + expires_in)


def test_a_token_round_trips() -> None:
    claims = _claims()
    assert TOKENS.read(TOKENS.issue(claims)) == claims


def test_a_changed_token_is_refused() -> None:
    body, _, signature = TOKENS.issue(_claims()).partition(".")
    assert TOKENS.read(f"{body}x.{signature}") is None
    assert (
        HMACShareTokens("another-secret-of-similar-length-xx").read(f"{body}.{signature}") is None
    )


@pytest.mark.parametrize("token", ["", "abc", "a.b", "é.é", "." * 20])
def test_garbage_is_refused(token: str) -> None:
    assert TOKENS.read(token) is None


# ------------------------------------------------------------------ ViewSharedTrip


def _view(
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
        _fake(_Trips(trip)),
        _fake(_Requests(request)),
        _fake(_Roster(roster)),
        TOKENS,
        lambda: NOW,
    )
    return view, TOKENS.issue(claims)


async def test_an_active_trip_opens() -> None:
    view, token = _view(trip_status=TripStatus.IN_PROGRESS, marked=PassengerStatus.PICKED_UP)

    assert (await view.load(token)).trip.status is TripStatus.IN_PROGRESS


@pytest.mark.parametrize(
    "kwargs",
    [
        {"trip_status": TripStatus.COMPLETED},
        {"trip_status": TripStatus.CANCELLED},
        {"request_status": RequestStatus.CANCELLED},
        {"request_status": RequestStatus.DECLINED},
        {"request_status": RequestStatus.PAYMENT_FAILED},
        {"trip_status": TripStatus.IN_PROGRESS, "marked": PassengerStatus.NO_SHOW},
        {"expires_in": timedelta(seconds=-1)},
    ],
)
async def test_an_ended_trip_is_410(kwargs: dict[str, Any]) -> None:
    view, token = _view(**kwargs)

    with pytest.raises(ShareLinkExpiredError):
        await view.load(token)


async def test_a_forged_link_is_404() -> None:
    view, _ = _view()

    with pytest.raises(ShareLinkNotFoundError):
        await view.load("not-a-real-token-at-all")


# ------------------------------------------------------------------ enrich_shared_trip


class _Profiles:
    def __init__(self, people: dict[UUID, SimpleNamespace]) -> None:
        self.people = people

    async def get_many(self, ids: Any) -> Any:
        return {i: p for i, p in self.people.items() if i in ids}


class _NoVehicle:
    async def get_vehicle(self, driver_id: UUID) -> Any:
        return None


class _NoPlan:
    async def get_plan(self, trip_id: UUID) -> Any:
        return None


@pytest.mark.parametrize("missing", ["driver", "rider"])
async def test_a_missing_name_from_accounts_is_an_error(missing: str) -> None:
    driver_id, rider_id = uuid4(), uuid4()
    trip = SimpleNamespace(id=uuid4(), driver_id=driver_id)
    request = SimpleNamespace(id=uuid4(), rider_id=rider_id)
    people = {
        driver_id: SimpleNamespace(first_name="Andrew"),
        rider_id: SimpleNamespace(first_name="Priya"),
    }
    del people[driver_id if missing == "driver" else rider_id]

    with pytest.raises(AccountsUnavailableError):
        await enrich_shared_trip(
            LoadedShare(_fake(trip), _fake(request)),
            _fake(_Profiles(people)),
            _fake(_NoVehicle()),
            _fake(_NoPlan()),
        )
