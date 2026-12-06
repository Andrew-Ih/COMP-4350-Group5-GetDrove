"""The best pickup order for a trip's accepted riders, and when each is reached (#160).

Pure arithmetic on a duration matrix, like ``insertion.py``. With at most 6 riders there
are at most 720 orders, so every one is tried.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from itertools import pairwise, permutations

MAX_STOPS = 6


@dataclass(frozen=True)
class StopPlan:
    """``order`` lists indexes into the stops given (0 = the first one passed in).
    ``offsets_seconds[i]`` is how long after the trip starts the i-th stop *in order* is
    reached. ``total_seconds`` is the whole drive, start to end."""

    order: tuple[int, ...]
    offsets_seconds: tuple[int, ...]
    total_seconds: int


def plan_stops(durations: Sequence[Sequence[float]], stop_count: int) -> StopPlan:
    """``durations[i][j]`` is the drive time in seconds from point i to point j, over: the
    start (0), the stops (1..n) and the end (n + 1). On a tie the order closest to the
    order given wins."""
    if not 0 <= stop_count <= MAX_STOPS:
        raise ValueError(f"A trip has between 0 and {MAX_STOPS} stops")
    size = stop_count + 2
    if len(durations) != size or any(len(row) != size for row in durations):
        raise ValueError(f"Expected a {size}x{size} matrix for {stop_count} stops")

    end = stop_count + 1

    def nodes_of(order: tuple[int, ...]) -> list[int]:
        return [0, *(index + 1 for index in order), end]

    def drive_time(order: tuple[int, ...]) -> float:
        return sum(durations[a][b] for a, b in pairwise(nodes_of(order)))

    best = min(permutations(range(stop_count)), key=drive_time)  # first of equals wins

    elapsed = 0.0
    reached: list[float] = []
    for a, b in pairwise(nodes_of(best)):
        elapsed += durations[a][b]
        reached.append(elapsed)
    return StopPlan(
        order=best,
        offsets_seconds=tuple(round(seconds) for seconds in reached[:-1]),
        total_seconds=round(reached[-1]),
    )
