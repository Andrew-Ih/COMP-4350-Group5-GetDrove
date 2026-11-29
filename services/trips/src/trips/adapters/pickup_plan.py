"""Read the shared #160 plan contract; unavailable plans produce null times."""

from uuid import UUID

import httpx
from pydantic import AwareDatetime, BaseModel, Field, ValidationError

from trips.application.ports import PickupPlan, PlannedStop


class _Stop(BaseModel):
    request_id: UUID = Field(alias="requestId")
    order: int = Field(ge=1, strict=True)
    planned_at: AwareDatetime = Field(alias="plannedAt")


class _Plan(BaseModel):
    trip_id: UUID = Field(alias="tripId")
    stops: list[_Stop]
    planned_arrival_at: AwareDatetime = Field(alias="plannedArrivalAt")
    fixed: bool
    computed_at: AwareDatetime = Field(alias="computedAt")


class HTTPPickupPlanService:
    def __init__(self, client: httpx.AsyncClient) -> None:
        self.client = client

    async def get_plan(self, trip_id: UUID) -> PickupPlan | None:
        try:
            response = await self.client.get(f"/internal/trips/{trip_id}/pickup-plan")
            if response.status_code != 200:
                return None
            plan = _Plan.model_validate_json(response.content)
        except (httpx.HTTPError, ValidationError):
            return None
        if plan.trip_id != trip_id:
            return None
        ids = [s.request_id for s in plan.stops]
        orders = [s.order for s in plan.stops]
        if len(set(ids)) != len(ids) or len(set(orders)) != len(orders):
            return None
        return PickupPlan(
            [PlannedStop(s.request_id, s.order, s.planned_at) for s in plan.stops],
            plan.planned_arrival_at,
        )
