import pytest

from routing.domain.stop_plan import StopPlan, plan_stops

Point = tuple[int, int]


def matrix(start: Point, stops: list[Point], end: Point) -> list[list[int]]:
    points = [start, *stops, end]
    return [[abs(a[0] - b[0]) + abs(a[1] - b[1]) for b in points] for a in points]


def test_no_riders_is_just_the_drive() -> None:
    assert plan_stops(matrix((0, 0), [], (10, 0)), 0) == StopPlan((), (), 10)


def test_one_rider_is_reached_on_the_way() -> None:
    assert plan_stops(matrix((0, 0), [(4, 0)], (10, 0)), 1) == StopPlan((0,), (4,), 10)


def test_riders_are_picked_up_in_the_order_along_the_road() -> None:
    plan = plan_stops(matrix((0, 0), [(8, 0), (3, 0)], (10, 0)), 2)

    assert plan == StopPlan((1, 0), (3, 8), 10)


def test_a_side_trip_is_visited_where_it_costs_least() -> None:
    plan = plan_stops(matrix((0, 0), [(2, 0), (6, 1), (4, 0)], (10, 0)), 3)

    assert plan.order == (0, 2, 1)


def test_a_tie_keeps_the_given_order() -> None:
    plan = plan_stops(matrix((0, 0), [(4, 1), (4, -1)], (8, 0)), 2)

    assert plan.order == (0, 1)


def test_six_riders_are_planned() -> None:
    stops = [(x, 0) for x in (12, 2, 10, 4, 8, 6)]
    plan = plan_stops(matrix((0, 0), stops, (14, 0)), 6)

    assert plan.order == (1, 3, 5, 4, 2, 0)
    assert plan.offsets_seconds == (2, 4, 6, 8, 10, 12)
    assert plan.total_seconds == 14


def test_more_than_six_riders_is_refused() -> None:
    with pytest.raises(ValueError, match="between 0 and 6"):
        plan_stops([[0] * 9 for _ in range(9)], 7)


def test_a_matrix_of_the_wrong_shape_is_refused() -> None:
    with pytest.raises(ValueError, match="4x4"):
        plan_stops([[0, 1], [1, 0]], 2)
