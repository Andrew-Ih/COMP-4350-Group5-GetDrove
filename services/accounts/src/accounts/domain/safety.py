"""Private reports and directional user blocks."""

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal
from uuid import UUID, uuid4

from common_web import InvalidInputError

ReportReason = Literal["unsafe_driving", "no_show", "harassment", "inappropriate", "other"]


class CannotBlockSelfError(InvalidInputError):
    code = "cannot_block_self"
    title = "You cannot block yourself"


class CannotReportSelfError(InvalidInputError):
    code = "cannot_report_self"
    title = "You cannot report yourself"


@dataclass(frozen=True)
class BlockedPerson:
    user_id: UUID
    first_name: str
    blocked_at: datetime


@dataclass(frozen=True)
class Report:
    reporter_id: UUID
    user_id: UUID
    reason: ReportReason
    trip_id: UUID | None
    details: str | None
    created_at: datetime
    id: UUID = field(default_factory=uuid4)

    def __post_init__(self) -> None:
        if self.reporter_id == self.user_id:
            raise CannotReportSelfError()
        if self.reason not in {"unsafe_driving", "no_show", "harassment", "inappropriate", "other"}:
            raise InvalidInputError("Unknown report reason")
        if self.details is not None:
            object.__setattr__(self, "details", self.details.strip())
            if len(self.details) > 1000:
                raise InvalidInputError("Report details must be at most 1000 characters")
