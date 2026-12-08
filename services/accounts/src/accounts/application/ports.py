"""Ports: the interfaces (``typing.Protocol``) that use cases need from the outside world.

Adapters implement these, and tests use in-memory fakes.
"""

from collections.abc import Collection, Mapping, Sequence
from datetime import datetime, timedelta
from typing import Protocol, Self
from uuid import UUID

from accounts.domain.driver import DriverProfile, DriverStatus
from accounts.domain.email import Email
from accounts.domain.ratings import CompletedTrip, PendingRating, Rating, RatingWindow
from accounts.domain.refresh_token import RefreshToken
from accounts.domain.reputation import Reputation
from accounts.domain.safety import BlockedPerson, Report
from accounts.domain.user import User
from accounts.domain.verification import VerificationToken
from events import EventPublisher


class Clock(Protocol):
    """The current time. Tests use a fixed clock to check expiry without waiting."""

    def now(self) -> datetime:
        """The current time, timezone-aware, in UTC."""
        ...


class PasswordHasher(Protocol):
    """Turns passwords into one-way hashes and checks them (Argon2id, ADR 0020)."""

    def hash(self, password: str) -> str:
        """A new hash with its own random salt; the same password hashes differently each
        time."""
        ...

    def verify(self, password_hash: str, password: str) -> bool:
        """Whether ``password`` matches ``password_hash``. False for a wrong password or a
        damaged hash; never raises for those."""
        ...

    def verify_dummy(self, password: str) -> None:
        """Takes as long as ``verify`` but checks nothing. Login calls it when there's no
        account, so response times don't reveal which emails are registered."""
        ...


class AccessTokenIssuer(Protocol):
    """Makes the short-lived access token other services check (ADR 0006)."""

    @property
    def lifetime(self) -> timedelta:
        """How long a token is valid (15 minutes); sent to the client as ``expiresIn``."""
        ...

    def issue(self, user: User, now: datetime) -> str:
        """A signed token for ``user``, valid from ``now`` for ``lifetime``."""
        ...


class UserRepository(Protocol):
    """Saves and finds accounts. Implementations never commit; the use case does."""

    async def add(self, user: User) -> None:
        """Saves a new user. Raises ``EmailTakenError`` if the email is already used."""
        ...

    async def get(self, user_id: UUID) -> User | None:
        """The user with this ID, or None."""
        ...

    async def get_by_email(self, email: Email) -> User | None:
        """The user with this email, or None."""
        ...

    async def get_many(self, user_ids: Sequence[UUID]) -> list[User]:
        """The users with these IDs, in no particular order. Unknown IDs are left out."""
        ...

    async def save(self, user: User) -> None:
        """Saves changes to an existing user, e.g. that their email is now verified."""
        ...

    async def admin_ids(self, *, for_update: bool = False) -> list[UUID]:
        """The IDs of every admin. With ``for_update``, their rows stay locked until the
        transaction ends, so two removals at once can't both see "another admin is left"."""
        ...


class VerificationTokenRepository(Protocol):
    """Email verification tokens. Only hashes are stored. Implementations never commit."""

    async def add(self, token: VerificationToken) -> None:
        """Saves a new token."""
        ...

    async def get_by_hash(self, token_hash: str) -> VerificationToken | None:
        """The token with this hash, or None. Locked until the transaction ends, so two
        clicks on the same link at once can't both use it."""
        ...

    async def save(self, token: VerificationToken) -> None:
        """Saves changes to a token, i.e. that it was used."""
        ...

    async def consume_active_for_user(self, user_id: UUID, now: datetime) -> None:
        """Marks all of the user's unused tokens as used, so older links stop working
        when a new one is sent."""
        ...


class RefreshTokenRepository(Protocol):
    """Refresh ("stay logged in") tokens. Only hashes are stored. Implementations never
    commit."""

    async def add(self, token: RefreshToken) -> None:
        """Saves a new token."""
        ...

    async def get_by_hash(self, token_hash: str) -> RefreshToken | None:
        """The token with this hash, or None. Locked until the transaction ends, so the
        same token can't be swapped twice at once."""
        ...

    async def save(self, token: RefreshToken) -> None:
        """Saves changes to a token: that it was revoked, and what replaced it."""
        ...

    async def revoke_all_for_user(self, user_id: UUID, now: datetime) -> None:
        """Revokes every one of the user's tokens still in use: ends all their sessions,
        e.g. when a stolen token is being reused."""
        ...


class DriverProfileRepository(Protocol):
    """Applications to drive (#8). Implementations never commit."""

    async def get(self, user_id: UUID, *, for_update: bool = False) -> DriverProfile | None:
        """The user's application, or None if they've never applied or saved a vehicle.
        ``for_update`` locks it until the transaction ends, for changes that check its
        status first."""
        ...

    async def save(self, profile: DriverProfile) -> None:
        """Creates or updates the application."""
        ...

    async def list_by_status(self, status: DriverStatus) -> list[DriverProfile]:
        """Applications with this status, oldest upload first (#127)."""
        ...

    async def get_many(self, user_ids: Collection[UUID]) -> dict[UUID, DriverProfile]:
        """These users' applications, in one query. Users who never applied are left out."""
        ...


class ReputationRepository(Protocol):
    """Ratings, trips and no-shows (#143). Implementations never commit."""

    async def get_many(self, user_ids: Collection[UUID]) -> dict[UUID, Reputation]:
        """These users' reputations, in one query. Users with no row yet are left out:
        their numbers are all zero."""
        ...

    async def lock_many(self, user_ids: Collection[UUID]) -> None:
        """Ensure rows exist and lock them in UUID order until the caller commits."""
        ...

    async def save_rating_totals(self, totals: Mapping[UUID, tuple[int, int]]) -> None:
        """Replace only rating sum/count, preserving completed trips and no-shows."""
        ...

    async def increment_completed(self, user_ids: Collection[UUID]) -> None:
        """Atomically add one completion per distinct participant; never commit."""
        ...

    async def increment_no_shows(self, user_id: UUID) -> None:
        """Atomically add one no-show to this rider (#170); never commit."""
        ...

    async def increment_late_cancellations(self, user_id: UUID) -> None:
        """Atomically add one late cancellation to this driver (#134); never commit."""
        ...


class DocumentStorage(Protocol):
    """Where driver documents are kept (ADR 0011: a Docker volume). Only Accounts reads
    them, through permission-checked endpoints; keys never leave the service."""

    async def save(self, key: str, content: bytes) -> None:
        """Stores the file under ``key``, replacing any file already there."""
        ...

    async def read(self, key: str) -> bytes | None:
        """The file, or None if there's none under ``key``."""
        ...

    async def delete(self, key: str) -> None:
        """Removes the file; does nothing if it's already gone."""
        ...


class RatingRepository(Protocol):
    """Completion facts and rating pairs. All operations use the caller's transaction."""

    async def record_completion(self, trip: CompletedTrip) -> bool: ...
    async def completion(self, trip_id: UUID) -> CompletedTrip | None: ...
    async def add_window(self, window: RatingWindow) -> None: ...
    async def window(
        self, trip_id: UUID, rider_id: UUID, *, for_update: bool = False
    ) -> RatingWindow | None: ...
    async def save_window(self, window: RatingWindow) -> None: ...
    async def find(self, trip_id: UUID, rater_id: UUID, ratee_id: UUID) -> Rating | None: ...
    async def add(self, rating: Rating, rider_id: UUID) -> None: ...
    async def pending(self, rater_id: UUID, now: datetime) -> list[PendingRating]: ...
    async def visible_received(self, user_ids: Collection[UUID], now: datetime) -> list[Rating]:
        """Authoritative visible-only source for #168, including time-only release at 72h.
        No submission or background mutation is necessary to make a due row visible."""
        ...


class SafetyRepository(Protocol):
    async def block(self, blocker_id: UUID, blocked_id: UUID, now: datetime) -> bool:
        """Insert if absent; return whether this transaction created the block."""
        ...

    async def unblock(self, blocker_id: UUID, blocked_id: UUID) -> None: ...
    async def outgoing(self, user_id: UUID) -> list[BlockedPerson]: ...
    async def related(self, user_id: UUID) -> list[UUID]: ...
    async def report(self, report: Report) -> None: ...


class UnitOfWork(Protocol):
    """One use case's database work: the repositories and the event publisher share one
    transaction, so changes and the events about them are saved together or not at all.

    Use it as ``async with uow: ... await uow.commit()``. Leaving the block without
    committing (returning early or raising) rolls everything back.
    """

    @property
    def users(self) -> UserRepository: ...

    @property
    def verification_tokens(self) -> VerificationTokenRepository: ...

    @property
    def refresh_tokens(self) -> RefreshTokenRepository: ...

    @property
    def drivers(self) -> DriverProfileRepository: ...

    @property
    def reputation(self) -> ReputationRepository: ...

    @property
    def ratings(self) -> RatingRepository: ...

    @property
    def safety(self) -> SafetyRepository: ...

    @property
    def events(self) -> EventPublisher: ...

    async def __aenter__(self) -> Self: ...

    async def __aexit__(self, *exc_info: object) -> None: ...

    async def commit(self) -> None: ...
