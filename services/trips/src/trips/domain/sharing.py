"""Sharing a trip with someone outside the app (#79, #81)."""

from datetime import datetime, timedelta

from common_web.errors import ConflictError, DomainError, ForbiddenError, NotFoundError

SHARE_GRACE = timedelta(hours=2)


class NotAcceptedRiderError(ForbiddenError):
    code = "not_accepted_rider"
    title = "Only riders accepted on this trip can share it"


class TripNotShareableError(ConflictError):
    code = "trip_not_shareable"
    title = "The trip is completed or cancelled, or the rider is no longer on it"


class ShareLinkNotFoundError(NotFoundError):
    code = "share_link_not_found"
    title = "Not a valid share link"

    def __init__(self) -> None:
        super().__init__("This share link doesn't work")


class ShareLinkExpiredError(DomainError):
    status = 410
    code = "share_link_expired"
    title = "The trip has ended or the link expired"

    def __init__(self) -> None:
        super().__init__("This trip has ended, so the link no longer works")


def share_expiry(departure_at: datetime, planned_arrival_at: datetime | None) -> datetime:
    """Two hours after planned arrival, or after departure if there's no plan (D10)."""
    return (planned_arrival_at or departure_at) + SHARE_GRACE
