"""Errors raised when computing or reading a route."""

from common_web.errors import DomainError, InvalidField, InvalidInputError, NotFoundError


class NoRouteError(InvalidInputError):
    """OSRM can't drive between the two points (e.g. one is nowhere near a road)."""

    def __init__(self) -> None:
        message = "No driving route between the origin and the destination."
        super().__init__(
            message,
            errors=[
                InvalidField(field="origin", message=message),
                InvalidField(field="destination", message=message),
            ],
        )


class NoWalkingRouteError(InvalidInputError):
    """OSRM can't walk between the two points (e.g. one is nowhere near a path) (#471)."""

    def __init__(self) -> None:
        message = "No walking route between the origin and the destination."
        super().__init__(
            message,
            errors=[
                InvalidField(field="origin", message=message),
                InvalidField(field="destination", message=message),
            ],
        )


class WalkTooFarError(InvalidInputError):
    """The points are further apart than anyone would walk to a pickup (#471)."""

    def __init__(self, max_meters: int) -> None:
        message = f"The points are more than {max_meters / 1000:g} km apart."
        super().__init__(message, errors=[InvalidField(field="destination", message=message)])


class RouteNotFoundError(NotFoundError):
    code = "route_not_found"
    title = "Route not found"

    def __init__(self) -> None:
        super().__init__("No route for this trip")


class RoutingEngineUnavailableError(DomainError):
    status = 503
    code = "routing_engine_unavailable"
    title = "Routing engine unavailable"

    def __init__(self) -> None:
        super().__init__("The routing engine is unavailable or too slow. Please try again.")


class GeocodingUnavailableError(DomainError):
    """The address lookup (ADR 0027) is down, too slow, or too busy right now (#257)."""

    status = 503
    code = "geocoding_unavailable"
    title = "Address lookup unavailable"

    def __init__(self) -> None:
        super().__init__(
            "We can't look up addresses right now. Try again, or tap the map to choose your area."
        )


class PickupPlanNotFoundError(NotFoundError):
    code = "trip_not_found"
    title = "Pickup plan not found"

    def __init__(self) -> None:
        super().__init__("No route or plan for this trip")
