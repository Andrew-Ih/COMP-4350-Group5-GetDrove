"""In-memory fakes of Accounts' ports, so use cases can be tested without a database::

    uow, clock = FakeUnitOfWork(), FakeClock()
    await VerifyEmail(uow, FakeAccessTokenIssuer(), clock)(token)
    assert uow.committed

Like ``common_security.testing``: for tests only, never used by the running service.
"""

import hashlib
from collections.abc import Collection, Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Literal, Self
from uuid import UUID

from accounts.domain.driver import DriverProfile, DriverStatus
from accounts.domain.email import Email
from accounts.domain.errors import EmailTakenError
from accounts.domain.ratings import CompletedTrip, PendingRating, Rating, RatingWindow
from accounts.domain.refresh_token import RefreshToken
from accounts.domain.reputation import Reputation
from accounts.domain.safety import BlockedPerson, Report
from accounts.domain.user import User
from accounts.domain.verification import VerificationToken
from events import EventPayload

FIXED_NOW = datetime(2026, 10, 15, 9, 0, tzinfo=UTC)


class FakeClock:
    """A clock that only moves when a test sets ``current``."""

    __test__ = False  # not a pytest test class

    def __init__(self, now: datetime = FIXED_NOW) -> None:
        self.current = now

    def now(self) -> datetime:
        return self.current


class FakePasswordHasher:
    """Fast and predictable, and like a real hash it never contains the password."""

    def __init__(self) -> None:
        self.dummy_checks = 0

    def hash(self, password: str) -> str:
        return "fake$" + hashlib.sha256(password.encode()).hexdigest()

    def verify(self, password_hash: str, password: str) -> bool:
        return password_hash == self.hash(password)

    def verify_dummy(self, password: str) -> None:
        self.dummy_checks += 1


class FakeAccessTokenIssuer:
    """Readable stand-in tokens: ``access:<user id>:<issued at>``."""

    lifetime = timedelta(minutes=15)

    def issue(self, user: User, now: datetime) -> str:
        return f"access:{user.id}:{now.isoformat()}"


class FakeUsers:
    """Stores copies, like a database: changing a User does nothing until ``save``."""

    def __init__(self) -> None:
        self.rows: dict[UUID, User] = {}

    async def add(self, user: User) -> None:
        if any(existing.email == user.email for existing in self.rows.values()):
            raise EmailTakenError("An account with this email already exists")
        self.rows[user.id] = replace(user)

    async def get(self, user_id: UUID) -> User | None:
        user = self.rows.get(user_id)
        return replace(user) if user else None

    async def get_by_email(self, email: Email) -> User | None:
        found = [user for user in self.rows.values() if user.email == email]
        return replace(found[0]) if found else None

    async def get_many(self, user_ids: Sequence[UUID]) -> list[User]:
        return [replace(self.rows[i]) for i in dict.fromkeys(user_ids) if i in self.rows]

    async def save(self, user: User) -> None:
        self.rows[user.id] = replace(user)

    async def admin_ids(self, *, for_update: bool = False) -> list[UUID]:
        return sorted(user.id for user in self.rows.values() if user.is_admin)


class FakeVerificationTokens:
    def __init__(self) -> None:
        self.rows: dict[UUID, VerificationToken] = {}

    async def add(self, token: VerificationToken) -> None:
        self.rows[token.id] = replace(token)

    async def get_by_hash(self, token_hash: str) -> VerificationToken | None:
        found = [token for token in self.rows.values() if token.token_hash == token_hash]
        return replace(found[0]) if found else None

    async def save(self, token: VerificationToken) -> None:
        self.rows[token.id] = replace(token)

    async def consume_active_for_user(self, user_id: UUID, now: datetime) -> None:
        for token in self.rows.values():
            if token.user_id == user_id and token.consumed_at is None:
                token.consumed_at = now


class FakeRefreshTokens:
    def __init__(self) -> None:
        self.rows: dict[UUID, RefreshToken] = {}

    async def add(self, token: RefreshToken) -> None:
        self.rows[token.id] = replace(token)

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        found = [token for token in self.rows.values() if token.token_hash == token_hash]
        return replace(found[0]) if found else None

    async def save(self, token: RefreshToken) -> None:
        self.rows[token.id] = replace(token)

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        for token in self.rows.values():
            if token.user_id == user_id and token.revoked_at is None:
                token.revoked_at = now


class FakeDriverProfiles:
    def __init__(self) -> None:
        self.rows: dict[UUID, DriverProfile] = {}

    async def get(self, user_id: UUID, *, for_update: bool = False) -> DriverProfile | None:
        profile = self.rows.get(user_id)
        return replace(profile) if profile else None

    async def save(self, profile: DriverProfile) -> None:
        self.rows[profile.user_id] = replace(profile)

    async def list_by_status(self, status: DriverStatus) -> list[DriverProfile]:
        found = [replace(p) for p in self.rows.values() if p.status is status]
        return sorted(found, key=lambda p: (p.submitted_at is None, p.submitted_at, p.user_id))

    async def get_many(self, user_ids: Collection[UUID]) -> dict[UUID, DriverProfile]:
        return {i: replace(self.rows[i]) for i in user_ids if i in self.rows}


class FakeReputation:
    """In-memory reputation rows, including the real adapter's rating/count updates."""

    def __init__(self) -> None:
        self.rows: dict[UUID, Reputation] = {}

    async def get_many(self, user_ids: Collection[UUID]) -> dict[UUID, Reputation]:
        return {i: self.rows[i] for i in user_ids if i in self.rows}

    async def lock_many(self, user_ids: Collection[UUID]) -> None:
        for user_id in user_ids:
            self.rows.setdefault(user_id, Reputation(user_id))

    async def save_rating_totals(self, totals: Mapping[UUID, tuple[int, int]]) -> None:
        for user_id, (total, count) in totals.items():
            previous = self.rows.get(user_id, Reputation(user_id))
            self.rows[user_id] = replace(previous, rating_sum=total, rating_count=count)

    async def increment_completed(self, user_ids: Collection[UUID]) -> None:
        for user_id in set(user_ids):
            previous = self.rows.get(user_id, Reputation(user_id))
            self.rows[user_id] = replace(previous, trip_count=previous.trip_count + 1)

    async def increment_no_shows(self, user_id: UUID) -> None:
        previous = self.rows.get(user_id, Reputation(user_id))
        self.rows[user_id] = replace(previous, no_show_count=previous.no_show_count + 1)

    async def increment_late_cancellations(self, user_id: UUID) -> None:
        previous = self.rows.get(user_id, Reputation(user_id))
        self.rows[user_id] = replace(
            previous, late_cancellation_count=previous.late_cancellation_count + 1
        )


class FakeDocumentStorage:
    """Files in a dict. ``fail_on_save`` makes the next save raise, for testing cleanup."""

    def __init__(self) -> None:
        self.files: dict[str, bytes] = {}
        self.fail_on_save = False

    async def save(self, key: str, content: bytes) -> None:
        if self.fail_on_save:
            raise OSError("disk full")
        self.files[key] = content

    async def read(self, key: str) -> bytes | None:
        return self.files.get(key)

    async def delete(self, key: str) -> None:
        self.files.pop(key, None)


class FakeEvents:
    def __init__(self) -> None:
        self.published: list[EventPayload] = []

    async def publish(self, event: EventPayload) -> None:
        self.published.append(event)


class FakeRatings:
    def __init__(self, users: FakeUsers) -> None:
        self.users = users
        self.completions: dict[UUID, CompletedTrip] = {}
        self.windows: dict[tuple[UUID, UUID], RatingWindow] = {}
        self.rows: dict[tuple[UUID, UUID, UUID], Rating] = {}

    async def record_completion(self, trip: CompletedTrip) -> bool:
        if trip.trip_id in self.completions:
            return False
        self.completions[trip.trip_id] = trip
        return True

    async def completion(self, trip_id: UUID) -> CompletedTrip | None:
        return self.completions.get(trip_id)

    async def add_window(self, window: RatingWindow) -> None:
        self.windows[window.trip_id, window.rider_id] = window

    async def window(
        self, trip_id: UUID, rider_id: UUID, *, for_update: bool = False
    ) -> RatingWindow | None:
        return self.windows.get((trip_id, rider_id))

    async def save_window(self, window: RatingWindow) -> None:
        self.windows[window.trip_id, window.rider_id] = window

    async def find(self, trip_id: UUID, rater_id: UUID, ratee_id: UUID) -> Rating | None:
        return self.rows.get((trip_id, rater_id, ratee_id))

    async def add(self, rating: Rating, rider_id: UUID) -> None:
        self.rows[rating.trip_id, rating.rater_id, rating.ratee_id] = rating

    async def pending(self, rater_id: UUID, now: datetime) -> list[PendingRating]:
        result = []
        for window in self.windows.values():
            trip = self.completions[window.trip_id]
            if trip.direction is None or not trip.completed_at <= now < window.closes_at:
                continue
            if rater_id == trip.driver_id:
                ratee_id = window.rider_id
                role: Literal["driver", "rider"] = "rider"
            elif rater_id == window.rider_id:
                ratee_id, role = trip.driver_id, "driver"
            else:
                continue
            if await self.find(trip.trip_id, rater_id, ratee_id):
                continue
            user = await self.users.get(ratee_id)
            if user:
                result.append(
                    PendingRating(
                        trip.trip_id,
                        trip.departure_at,
                        trip.direction,
                        ratee_id,
                        user.first_name,
                        role,
                        window.closes_at,
                    )
                )
        result.sort(key=lambda p: (p.trip_id, p.ratee_id))
        result.sort(key=lambda p: p.departure_at, reverse=True)
        return result

    async def visible_received(self, user_ids: Collection[UUID], now: datetime) -> list[Rating]:
        result = []
        for rating in self.rows.values():
            trip = self.completions[rating.trip_id]
            rider_id = trip.pair_rider(rating.rater_id, rating.ratee_id)
            if rating.ratee_id in user_ids and rating.visible_from(
                self.windows[rating.trip_id, rider_id], now
            ):
                result.append(rating)
        return sorted(result, key=lambda r: (r.created_at, r.id))


class FakeSafety:
    def __init__(self, users: FakeUsers) -> None:
        self.users = users
        self.blocks: dict[tuple[UUID, UUID], datetime] = {}
        self.reports: list[Report] = []

    async def block(self, blocker_id: UUID, blocked_id: UUID, now: datetime) -> bool:
        if (blocker_id, blocked_id) in self.blocks:
            return False
        self.blocks[blocker_id, blocked_id] = now
        return True

    async def unblock(self, blocker_id: UUID, blocked_id: UUID) -> None:
        self.blocks.pop((blocker_id, blocked_id), None)

    async def outgoing(self, user_id: UUID) -> list[BlockedPerson]:
        return sorted(
            [
                BlockedPerson(b, self.users.rows[b].first_name, at)
                for (a, b), at in self.blocks.items()
                if a == user_id
            ],
            key=lambda p: (-p.blocked_at.timestamp(), p.user_id),
        )

    async def related(self, user_id: UUID) -> list[UUID]:
        return sorted({b if a == user_id else a for a, b in self.blocks if user_id in (a, b)})

    async def report(self, report: Report) -> None:
        self.reports.append(report)


class FakeUnitOfWork:
    """Records whether the use case committed. Changes aren't rolled back on failure, so
    tests check ``committed`` instead."""

    def __init__(self) -> None:
        self.users = FakeUsers()
        self.verification_tokens = FakeVerificationTokens()
        self.refresh_tokens = FakeRefreshTokens()
        self.drivers = FakeDriverProfiles()
        self.reputation = FakeReputation()
        self.ratings = FakeRatings(self.users)
        self.safety = FakeSafety(self.users)
        self.events = FakeEvents()
        self.committed = False

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        pass

    async def commit(self) -> None:
        self.committed = True
