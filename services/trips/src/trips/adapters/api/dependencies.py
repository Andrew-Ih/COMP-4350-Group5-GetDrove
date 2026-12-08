"""Dependencies for Trips API handlers."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Annotated
from uuid import UUID

from fastapi import Depends, Request
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from common_web import current_request_id
from events.outbox import OutboxPublisher
from trips.adapters.accounts import (
    HTTPBlockLookup,
    HTTPDriverVehicleService,
    HTTPRiderProfileService,
)
from trips.adapters.events import OutboxTripEvents
from trips.adapters.payments import HTTPPricingService, HTTPRiderCardService
from trips.adapters.persistence.approved_drivers import SQLAlchemyApprovedDrivers
from trips.adapters.persistence.auto_accept_repository import (
    SQLAlchemyAutoAcceptRulesRepository,
)
from trips.adapters.persistence.repository import (
    SQLAlchemyTripRepository,
    SQLAlchemyTripSeriesRepository,
)
from trips.adapters.persistence.seat_request_repository import (
    SQLAlchemySeatRequestRepository,
)
from trips.adapters.persistence.tables import outbox
from trips.adapters.persistence.trip_execution_repository import SQLAlchemyTripExecutionRepository
from trips.adapters.pickup_plan import HTTPPickupPlanService
from trips.adapters.request_routing import HTTPRequestRoutingService
from trips.adapters.routing import HTTPRoutingService
from trips.adapters.share_tokens import HMACShareTokens
from trips.application.auto_accept import GetAutoAcceptRules, SetAutoAcceptRules
from trips.application.cancel_trip import CancelSeries, CancelTrip
from trips.application.decide_request import (
    AcceptRequest,
    CancelRequest,
    DeclineRequest,
    GetSeatRequest,
    RequestActionCommand,
)
from trips.application.list_trip_requests import (
    DriverRequest,
    ListTripRequests,
    ListTripRequestsCommand,
)
from trips.application.post_recurring_trip import (
    PostRecurringTrip,
    PostRecurringTripResult,
)
from trips.application.post_trip import PostTrip
from trips.application.request_seat import RequestSeat, RequestSeatCommand
from trips.application.rider_trips import ListRiderTrips
from trips.application.search_trips import SearchResult, SearchTrips
from trips.application.share_trip import (
    IssuedShare,
    SharedTripResult,
    ShareTrip,
    ViewSharedTrip,
    enrich_shared_trip,
)
from trips.application.trip_day import TripAction, TripDay, TripDayResult, enrich_trip_day
from trips.application.trip_detail import GetTripDetail, TripDetailResult
from trips.application.upcoming_trips import ListUpcomingTrips
from trips.domain.auto_accept import DEFAULT_MAX_NO_SHOWS, AutoAcceptRules
from trips.domain.entities import Trip, TripSeries
from trips.domain.errors import PricingUnavailableError
from trips.domain.request_errors import (
    AlreadyRequestedError,
    CardStatusUnavailableError,
    PaymentsUnavailableError,
)
from trips.domain.seat_request import SeatRequest
from trips.domain.values import Direction, Location, Point


class PostTripCommand:
    """Runs trip posting within a database transaction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRoutingService,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing

    async def execute(
        self,
        *,
        driver_id: UUID,
        direction: Direction,
        place: Location,
        departure_at: datetime,
        seats_total: int,
    ) -> Trip:
        async with self.session_factory() as session:
            repository = SQLAlchemyTripRepository(session)
            events = OutboxTripEvents(
                OutboxPublisher(
                    session,
                    outbox,
                    producer="trips",
                    correlation_id=current_request_id(),
                )
            )

            use_case = PostTrip(
                repository, self.routing, events, SQLAlchemyApprovedDrivers(session)
            )

            async with session.begin():
                return await use_case.execute(
                    driver_id=driver_id,
                    direction=direction,
                    place=place,
                    departure_at=departure_at,
                    seats_total=seats_total,
                )


def get_post_trip(request: Request) -> PostTripCommand:
    return PostTripCommand(
        session_factory=request.app.state.session_factory,
        routing=HTTPRoutingService(request.app.state.routing_client),
    )


PostTripService = Annotated[PostTripCommand, Depends(get_post_trip)]


class PostRecurringTripCommand:
    """Post a recurring series within one database transaction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRoutingService,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing

    async def execute(
        self,
        *,
        series: TripSeries,
    ) -> PostRecurringTripResult:
        # The approval check runs in prepare(), before the write transaction, so it gets its
        # own session: reading on `session` would start a transaction there early.
        async with self.session_factory() as session, self.session_factory() as lookup:
            trip_repository = SQLAlchemyTripRepository(session)
            series_repository = SQLAlchemyTripSeriesRepository(session)

            events = OutboxTripEvents(
                OutboxPublisher(
                    session,
                    outbox,
                    producer="trips",
                    correlation_id=current_request_id(),
                )
            )

            use_case = PostRecurringTrip(
                trip_repository=trip_repository,
                series_repository=series_repository,
                routing=self.routing,
                events=events,
                approved_drivers=SQLAlchemyApprovedDrivers(lookup),
            )

            candidates = await use_case.prepare(series)
            async with session.begin():
                await trip_repository.lock_driver(series.driver_id)
                return await use_case.execute(series, candidates)


def get_post_recurring_trip(
    request: Request,
) -> PostRecurringTripCommand:
    return PostRecurringTripCommand(
        session_factory=request.app.state.session_factory,
        routing=HTTPRoutingService(request.app.state.routing_client),
    )


PostRecurringTripService = Annotated[
    PostRecurringTripCommand,
    Depends(get_post_recurring_trip),
]


class CancelTripCommand:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def execute(self, *, trip_id: UUID, driver_id: UUID) -> Trip:
        async with self.session_factory.begin() as session:
            repository = SQLAlchemyTripRepository(session)
            events = OutboxTripEvents(
                OutboxPublisher(
                    session,
                    outbox,
                    producer="trips",
                    correlation_id=current_request_id(),
                )
            )
            return await CancelTrip(repository, events).execute(
                trip_id=trip_id, driver_id=driver_id
            )


def get_cancel_trip(request: Request) -> CancelTripCommand:
    return CancelTripCommand(request.app.state.session_factory)


CancelTripService = Annotated[CancelTripCommand, Depends(get_cancel_trip)]


class CancelSeriesCommand:
    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def execute(self, *, series_id: UUID, driver_id: UUID) -> list[Trip]:
        async with self.session_factory.begin() as session:
            use_case = CancelSeries(
                SQLAlchemyTripRepository(session),
                SQLAlchemyTripSeriesRepository(session),
                OutboxTripEvents(
                    OutboxPublisher(
                        session, outbox, producer="trips", correlation_id=current_request_id()
                    )
                ),
            )
            return await use_case.execute(series_id=series_id, driver_id=driver_id)


def get_cancel_series(request: Request) -> CancelSeriesCommand:
    return CancelSeriesCommand(request.app.state.session_factory)


CancelSeriesService = Annotated[CancelSeriesCommand, Depends(get_cancel_series)]


class SearchTripsQuery:
    """Runs a trip search, reading trips in its own database session."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRoutingService,
        pricing: HTTPPricingService,
        blocks: HTTPBlockLookup,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing
        self.pricing = pricing
        self.blocks = blocks

    async def execute(
        self, *, rider_id: UUID, rider: Point, direction: Direction, time: datetime
    ) -> list[SearchResult]:
        async with self.session_factory() as session:
            use_case = SearchTrips(
                SQLAlchemyTripRepository(session), self.routing, self.pricing, self.blocks
            )
            return await use_case.execute(rider_id, rider, direction, time)


def get_search_trips(request: Request) -> SearchTripsQuery:
    return SearchTripsQuery(
        session_factory=request.app.state.session_factory,
        routing=HTTPRoutingService(request.app.state.routing_client),
        pricing=HTTPPricingService(request.app.state.payments_client),
        blocks=HTTPBlockLookup(request.app.state.accounts_client),
    )


SearchTripsService = Annotated[SearchTripsQuery, Depends(get_search_trips)]


class TripDetailQuery:
    """Reads one trip's detail, in its own database session (#30)."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRoutingService,
        pricing: HTTPPricingService,
        vehicles: HTTPDriverVehicleService,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing
        self.pricing = pricing
        self.vehicles = vehicles

    async def execute(
        self, *, trip_id: UUID, viewer_id: UUID, rider: Point | None, exclude: Sequence[str]
    ) -> TripDetailResult:
        async with self.session_factory() as session:
            use_case = GetTripDetail(
                SQLAlchemyTripRepository(session),
                self.routing,
                self.pricing,
                SQLAlchemySeatRequestRepository(session),
                self.vehicles,
            )
            return await use_case.execute(trip_id, viewer_id, rider, exclude)


def get_trip_detail(request: Request) -> TripDetailQuery:
    return TripDetailQuery(
        session_factory=request.app.state.session_factory,
        routing=HTTPRoutingService(request.app.state.routing_client),
        pricing=HTTPPricingService(request.app.state.payments_client),
        vehicles=HTTPDriverVehicleService(request.app.state.accounts_client),
    )


TripDetailService = Annotated[TripDetailQuery, Depends(get_trip_detail)]


class UpcomingTripsCommand:
    """Runs the driver's My Trips query."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.clock = clock

    async def execute(self, *, driver_id: UUID, past: bool) -> list[Trip]:
        async with self.session_factory() as session:
            repository = SQLAlchemyTripRepository(session)
            use_case = ListUpcomingTrips(repository, self.clock)
            return await use_case.execute(driver_id=driver_id, past=past)


def get_upcoming_trips(request: Request) -> UpcomingTripsCommand:
    return UpcomingTripsCommand(
        session_factory=request.app.state.session_factory,
    )


UpcomingTripsService = Annotated[UpcomingTripsCommand, Depends(get_upcoming_trips)]


class RiderTripsQuery:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.clock = clock

    async def execute(self, *, rider_id: UUID, past: bool) -> list[tuple[Trip, SeatRequest]]:
        async with self.session_factory() as session:
            use_case = ListRiderTrips(SQLAlchemySeatRequestRepository(session), self.clock)
            return await use_case.execute(rider_id, past=past)


def get_rider_trips(request: Request) -> RiderTripsQuery:
    return RiderTripsQuery(request.app.state.session_factory)


RiderTripsService = Annotated[RiderTripsQuery, Depends(get_rider_trips)]


class RequestSeatRunner:
    """Runs a seat request within a database transaction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRequestRoutingService,
        pricing: HTTPPricingService,
        cards: HTTPRiderCardService,
        riders: HTTPRiderProfileService,
        blocks: HTTPBlockLookup,
        max_no_shows: int = DEFAULT_MAX_NO_SHOWS,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing
        self.pricing = pricing
        self.cards = cards
        self.riders = riders
        self.blocks = blocks
        self.max_no_shows = max_no_shows

    async def execute(self, command: RequestSeatCommand) -> SeatRequest:
        try:
            async with self.session_factory() as session:
                events = OutboxTripEvents(
                    OutboxPublisher(
                        session,
                        outbox,
                        producer="trips",
                        correlation_id=current_request_id(),
                    )
                )
                use_case = RequestSeat(
                    trips=SQLAlchemyTripRepository(session),
                    requests=SQLAlchemySeatRequestRepository(session),
                    routing=self.routing,
                    pricing=self.pricing,
                    cards=self.cards,
                    events=events,
                    auto_accept=SQLAlchemyAutoAcceptRulesRepository(session),
                    riders=self.riders,
                    blocks=self.blocks,
                    max_no_shows=self.max_no_shows,
                )
                async with session.begin():
                    return await use_case.execute(command)
        except (PricingUnavailableError, CardStatusUnavailableError) as exc:
            raise PaymentsUnavailableError() from exc
        except IntegrityError as exc:
            if "uq_seat_requests_active_trip_rider" in str(exc.orig):
                raise AlreadyRequestedError() from exc
            raise


def get_request_seat(request: Request) -> RequestSeatRunner:
    return RequestSeatRunner(
        session_factory=request.app.state.session_factory,
        routing=HTTPRequestRoutingService(request.app.state.routing_client),
        pricing=HTTPPricingService(request.app.state.payments_client),
        cards=HTTPRiderCardService(request.app.state.payments_client),
        riders=HTTPRiderProfileService(request.app.state.accounts_client),
        blocks=HTTPBlockLookup(request.app.state.accounts_client),
        # Set from TRIPS_AUTO_ACCEPT_MAX_NO_SHOWS at startup (#171).
        max_no_shows=getattr(request.app.state, "auto_accept_max_no_shows", DEFAULT_MAX_NO_SHOWS),
    )


RequestSeatService = Annotated[RequestSeatRunner, Depends(get_request_seat)]


class DecideRequestRunner:
    """Runs accept, decline or cancel within one database transaction."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        routing: HTTPRequestRoutingService,
    ) -> None:
        self.session_factory = session_factory
        self.routing = routing

    def _parts(
        self, session: AsyncSession
    ) -> tuple[SQLAlchemyTripRepository, SQLAlchemySeatRequestRepository, OutboxTripEvents]:
        events = OutboxTripEvents(
            OutboxPublisher(session, outbox, producer="trips", correlation_id=current_request_id())
        )
        return SQLAlchemyTripRepository(session), SQLAlchemySeatRequestRepository(session), events

    async def get(self, request_id: UUID, user_id: UUID) -> SeatRequest:
        """Reads one request (#358); nothing is written."""
        async with self.session_factory() as session:
            trips, requests, _ = self._parts(session)
            return await GetSeatRequest(trips=trips, requests=requests).execute(request_id, user_id)

    async def accept(self, command: RequestActionCommand) -> SeatRequest:
        async with self.session_factory() as session:
            trips, requests, events = self._parts(session)
            async with session.begin():
                return await AcceptRequest(
                    trips=trips, requests=requests, events=events, routing=self.routing
                ).execute(command)

    async def decline(self, command: RequestActionCommand) -> SeatRequest:
        async with self.session_factory() as session:
            trips, requests, events = self._parts(session)
            async with session.begin():
                return await DeclineRequest(trips=trips, requests=requests, events=events).execute(
                    command
                )

    async def cancel(self, command: RequestActionCommand) -> SeatRequest:
        async with self.session_factory() as session:
            trips, requests, events = self._parts(session)
            async with session.begin():
                return await CancelRequest(trips=trips, requests=requests, events=events).execute(
                    command
                )


def get_decide_request(request: Request) -> DecideRequestRunner:
    return DecideRequestRunner(
        session_factory=request.app.state.session_factory,
        routing=HTTPRequestRoutingService(request.app.state.routing_client),
    )


DecideRequestService = Annotated[DecideRequestRunner, Depends(get_decide_request)]


class TripRequestsRunner:
    """Loads a trip's requests for its driver."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        riders: HTTPRiderProfileService,
    ) -> None:
        self.session_factory = session_factory
        self.riders = riders

    async def execute(self, command: ListTripRequestsCommand) -> list[DriverRequest]:
        async with self.session_factory() as session, session.begin():
            use_case = ListTripRequests(
                trips=SQLAlchemyTripRepository(session),
                requests=SQLAlchemySeatRequestRepository(session),
                riders=self.riders,
            )
            loaded = await use_case.load(command)
        return await use_case.build(loaded)


def get_trip_requests(request: Request) -> TripRequestsRunner:
    return TripRequestsRunner(
        session_factory=request.app.state.session_factory,
        riders=HTTPRiderProfileService(request.app.state.accounts_client),
    )


TripRequestsService = Annotated[TripRequestsRunner, Depends(get_trip_requests)]


class AutoAcceptRulesRunner:
    """Reads and saves a driver's auto-accept rules (#42)."""

    def __init__(self, session_factory: async_sessionmaker[AsyncSession]) -> None:
        self.session_factory = session_factory

    async def get(self, *, driver_id: UUID) -> AutoAcceptRules:
        async with self.session_factory() as session:
            repository = SQLAlchemyAutoAcceptRulesRepository(session)
            return await GetAutoAcceptRules(repository).execute(driver_id)

    async def set(self, *, driver_id: UUID, rules: AutoAcceptRules) -> AutoAcceptRules:
        async with self.session_factory.begin() as session:
            repository = SQLAlchemyAutoAcceptRulesRepository(session)
            return await SetAutoAcceptRules(repository).execute(driver_id, rules)


def get_auto_accept_rules(request: Request) -> AutoAcceptRulesRunner:
    return AutoAcceptRulesRunner(request.app.state.session_factory)


AutoAcceptRulesService = Annotated[AutoAcceptRulesRunner, Depends(get_auto_accept_rules)]


class TripDayRunner:
    """Commit lifecycle changes and events before enriching the response without locks."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        profiles: HTTPRiderProfileService,
        vehicles: HTTPDriverVehicleService,
        plans: HTTPPickupPlanService,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.profiles = profiles
        self.vehicles = vehicles
        self.plans = plans
        self.clock = clock

    async def execute(
        self,
        trip_id: UUID,
        viewer_id: UUID,
        action: TripAction | None = None,
        request_id: UUID | None = None,
    ) -> TripDayResult:
        async with self.session_factory.begin() as session:
            service = self._service(session)
            loaded = await service.load(trip_id, viewer_id, mutation=action is not None)
            if action is not None:
                await service.act(loaded, action, viewer_id, request_id)
        return await enrich_trip_day(loaded, self.profiles, self.vehicles, self.plans)

    def _service(self, session: AsyncSession) -> TripDay:
        return TripDay(
            SQLAlchemyTripRepository(session),
            SQLAlchemyTripExecutionRepository(session),
            OutboxTripEvents(
                OutboxPublisher(
                    session,
                    outbox,
                    producer="trips",
                    correlation_id=current_request_id(),
                )
            ),
            self.clock,
        )


def get_trip_day(request: Request) -> TripDayRunner:
    return TripDayRunner(
        request.app.state.session_factory,
        HTTPRiderProfileService(request.app.state.accounts_client),
        HTTPDriverVehicleService(request.app.state.accounts_client),
        HTTPPickupPlanService(request.app.state.routing_client),
    )


TripDayService = Annotated[TripDayRunner, Depends(get_trip_day)]


@dataclass(frozen=True)
class IssuedLink:
    url: str
    token: str
    expires_at: datetime


def share_url(public_url: str, token: str) -> str:
    return f"{public_url.rstrip('/')}/shared/{token}"


class ShareRunner:
    """Share links: database reads in one session, Accounts and Routing calls after it."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        tokens: HMACShareTokens,
        public_url: str,
        profiles: HTTPRiderProfileService,
        vehicles: HTTPDriverVehicleService,
        plans: HTTPPickupPlanService,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    ) -> None:
        self.session_factory = session_factory
        self.tokens = tokens
        self.public_url = public_url
        self.profiles = profiles
        self.vehicles = vehicles
        self.plans = plans
        self.clock = clock

    async def create(self, trip_id: UUID, rider_id: UUID) -> IssuedLink:
        async with self.session_factory() as session:
            use_case = ShareTrip(
                SQLAlchemyTripRepository(session),
                SQLAlchemySeatRequestRepository(session),
                SQLAlchemyTripExecutionRepository(session),
                self.tokens,
            )
            target = await use_case.authorize(trip_id, rider_id)
        issued: IssuedShare = use_case.issue(target, await self.plans.get_plan(trip_id))
        return IssuedLink(share_url(self.public_url, issued.token), issued.token, issued.expires_at)

    async def view(self, token: str) -> SharedTripResult:
        async with self.session_factory() as session:
            loaded = await ViewSharedTrip(
                SQLAlchemyTripRepository(session),
                SQLAlchemySeatRequestRepository(session),
                SQLAlchemyTripExecutionRepository(session),
                self.tokens,
                self.clock,
            ).load(token)
        return await enrich_shared_trip(loaded, self.profiles, self.vehicles, self.plans)


def get_share(request: Request) -> ShareRunner:
    return ShareRunner(
        request.app.state.session_factory,
        request.app.state.share_tokens,
        request.app.state.public_url,
        HTTPRiderProfileService(request.app.state.accounts_client),
        HTTPDriverVehicleService(request.app.state.accounts_client),
        HTTPPickupPlanService(request.app.state.routing_client),
    )


ShareService = Annotated[ShareRunner, Depends(get_share)]
