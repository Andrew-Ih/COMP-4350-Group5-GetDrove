"""Read a trip's pickup plan, for Trips' trip day (#160)."""

from uuid import UUID

from routing.application.ports import StopPlanRepository, StoredPlan
from routing.domain.errors import PickupPlanNotFoundError


class GetPickupPlan:
    def __init__(self, plans: StopPlanRepository) -> None:
        self.plans = plans

    async def execute(self, trip_id: UUID) -> StoredPlan:
        plan = await self.plans.get(trip_id)
        if plan is None:
            raise PickupPlanNotFoundError()
        return plan
