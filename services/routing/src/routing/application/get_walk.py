"""Application use case for the walking route to a pickup point, for the map (#471).

The rider's location is used for this one request: it isn't stored or logged.
"""

from routing.application.ports import WalkingRoute, WalkingRouter
from routing.domain.corridor import distance_meters
from routing.domain.errors import WalkTooFarError
from routing.domain.values import LatLng

# Pickup points are a short walk away; anything further apart is a mistake, not a walk,
# and would make OSRM work out a long route for nothing.
MAX_WALK_METERS = 3_000


class GetWalk:
    def __init__(self, walking: WalkingRouter) -> None:
        self.walking = walking

    async def execute(self, origin: LatLng, destination: LatLng) -> WalkingRoute:
        """The walk from ``origin`` to ``destination`` along streets and paths. Raise
        WalkTooFarError if they're more than ``MAX_WALK_METERS`` apart in a straight line."""
        if distance_meters(origin, destination) > MAX_WALK_METERS:
            raise WalkTooFarError(MAX_WALK_METERS)
        return await self.walking.walking_route(origin, destination)
