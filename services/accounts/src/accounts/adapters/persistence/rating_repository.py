"""Local completion projection and pair-locked ratings. No reputation writes."""

from collections.abc import Collection
from dataclasses import asdict
from datetime import datetime
from typing import cast
from uuid import UUID

from sqlalchemy import and_, case, exists, insert, or_, select, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncSession

from accounts.adapters.persistence.tables import rating_completions as completions
from accounts.adapters.persistence.tables import rating_windows as windows
from accounts.adapters.persistence.tables import ratings, trip_completion_events, users
from accounts.domain.ratings import CompletedTrip, Direction, PendingRating, Rating, RatingWindow


def _rating(row: RowMapping) -> Rating:
    return Rating(
        row["trip_id"],
        row["rater_id"],
        row["ratee_id"],
        row["stars"],
        row["comment"],
        row["created_at"],
        row["id"],
    )


class SqlRatingRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def record_completion_event(self, event_id: UUID, trip: CompletedTrip) -> bool:
        result = await self._session.execute(
            pg_insert(trip_completion_events)
            .values(event_id=event_id, **asdict(trip))
            .on_conflict_do_nothing(index_elements=[trip_completion_events.c.event_id])
            .returning(trip_completion_events.c.event_id)
        )
        return result.scalar_one_or_none() is not None

    async def record_completion(self, trip: CompletedTrip) -> bool:
        result = await self._session.execute(
            pg_insert(completions)
            .values(**asdict(trip))
            .on_conflict_do_nothing(index_elements=[completions.c.trip_id])
            .returning(completions.c.trip_id)
        )
        return result.scalar_one_or_none() is not None

    async def completion(self, trip_id: UUID) -> CompletedTrip | None:
        row = (
            (
                await self._session.execute(
                    select(completions).where(completions.c.trip_id == trip_id)
                )
            )
            .mappings()
            .one_or_none()
        )
        return (
            CompletedTrip(
                row["trip_id"],
                row["driver_id"],
                tuple(row["rider_ids"]),
                row["departure_at"],
                row["completed_at"],
                row["direction"],
            )
            if row
            else None
        )

    async def add_window(self, window: RatingWindow) -> None:
        await self._session.execute(
            insert(windows).values(
                trip_id=window.trip_id,
                rider_id=window.rider_id,
                closes_at=window.closes_at,
                reveals_at=window.reveals_at,
            )
        )

    async def window(
        self, trip_id: UUID, rider_id: UUID, *, for_update: bool = False
    ) -> RatingWindow | None:
        query = select(windows).where(windows.c.trip_id == trip_id, windows.c.rider_id == rider_id)
        if for_update:
            query = query.with_for_update()
        row = (await self._session.execute(query)).mappings().one_or_none()
        return (
            RatingWindow(row["trip_id"], row["rider_id"], row["closes_at"], row["reveals_at"])
            if row
            else None
        )

    async def save_window(self, window: RatingWindow) -> None:
        await self._session.execute(
            update(windows)
            .where(windows.c.trip_id == window.trip_id, windows.c.rider_id == window.rider_id)
            .values(reveals_at=window.reveals_at)
        )

    async def find(self, trip_id: UUID, rater_id: UUID, ratee_id: UUID) -> Rating | None:
        row = (
            (
                await self._session.execute(
                    select(ratings).where(
                        ratings.c.trip_id == trip_id,
                        ratings.c.rater_id == rater_id,
                        ratings.c.ratee_id == ratee_id,
                    )
                )
            )
            .mappings()
            .one_or_none()
        )
        return _rating(row) if row else None

    async def add(self, rating: Rating, rider_id: UUID) -> None:
        await self._session.execute(
            insert(ratings).values(
                id=rating.id,
                trip_id=rating.trip_id,
                rider_id=rider_id,
                rater_id=rating.rater_id,
                ratee_id=rating.ratee_id,
                stars=rating.stars,
                comment=rating.comment,
                created_at=rating.created_at,
            )
        )

    async def pending(self, rater_id: UUID, now: datetime) -> list[PendingRating]:
        ratee = case(
            (completions.c.driver_id == rater_id, windows.c.rider_id), else_=completions.c.driver_id
        )
        already_rated = exists(
            select(ratings.c.id).where(
                ratings.c.trip_id == windows.c.trip_id,
                ratings.c.rater_id == rater_id,
                ratings.c.ratee_id == ratee,
            )
        ).correlate(windows, completions)
        query = (
            select(
                windows.c.trip_id,
                completions.c.departure_at,
                completions.c.direction,
                ratee.label("ratee_id"),
                users.c.first_name,
                windows.c.closes_at,
                case((completions.c.driver_id == rater_id, "rider"), else_="driver").label("role"),
            )
            .select_from(windows.join(completions).join(users, users.c.id == ratee))
            .where(
                or_(completions.c.driver_id == rater_id, windows.c.rider_id == rater_id),
                completions.c.direction.is_not(None),
                completions.c.completed_at <= now,
                windows.c.closes_at > now,
                ~already_rated,
            )
            .order_by(completions.c.departure_at.desc(), windows.c.trip_id, ratee)
        )
        rows = (await self._session.execute(query)).mappings()
        return [
            PendingRating(
                row["trip_id"],
                row["departure_at"],
                cast(Direction, row["direction"]),
                row["ratee_id"],
                row["first_name"],
                row["role"],
                row["closes_at"],
            )
            for row in rows
        ]

    async def visible_received(self, user_ids: Collection[UUID], now: datetime) -> list[Rating]:
        # A time predicate, not a submission-triggered job: #168 can observe release
        # at 72 hours even when nobody submits another rating.
        query = (
            select(ratings)
            .join(
                windows,
                and_(
                    ratings.c.trip_id == windows.c.trip_id,
                    ratings.c.rider_id == windows.c.rider_id,
                ),
            )
            .where(
                ratings.c.ratee_id.in_(user_ids),
                windows.c.reveals_at <= now,
                ratings.c.created_at <= now,
            )
            .order_by(ratings.c.created_at, ratings.c.id)
        )
        return [_rating(row) for row in (await self._session.execute(query)).mappings()]
