from pathlib import Path

from scheduler import Scenario, Scheduler
from scheduler.engine import BusRuntime
from scheduler.models.bus import Bus
from scheduler.models.route import Route, RouteNode
from scheduler.models.scenario import SchedulingConfig, Weights


def test_all_scenarios_complete_and_have_feasible_charging_plans() -> None:
    for path in sorted(Path("scenarios").glob("scenario*.json")):
        scenario = Scenario.from_file(path)
        result = Scheduler(scenario).run()

        assert result.completed_buses == len(scenario.buses)
        for bus in result.buses.values():
            assert bus.destination_arrival is not None


def test_charger_capacity_never_overlaps() -> None:
    scenario = Scenario.from_file("scenarios/scenario5.json")
    result = Scheduler(scenario).run()

    for charges in result.stations.values():
        by_charger: dict[int, list[tuple[int, int]]] = {}
        for charge in charges:
            by_charger.setdefault(charge.charger_id, []).append((charge.start, charge.end))

        for intervals in by_charger.values():
            intervals.sort()
            for previous, current in zip(intervals, intervals[1:]):
                assert previous[1] <= current[0]


def test_single_charger_handles_same_minute_arrivals_deterministically() -> None:
    scenario = Scenario(
        name="same minute",
        weights=Weights(),
        route=Route(
            speed_kmph=60,
            nodes=[
                RouteNode("Start", 0, endpoint=True),
                RouteNode("A", 120, chargers=1),
                RouteNode("End", 240, endpoint=True),
            ],
        ),
        buses=[
            Bus(f"bus-{index:02d}", "kpn", "forward", "19:00")
            for index in range(10)
        ],
        config=SchedulingConfig(battery_range_km=120, charge_minutes=25),
        raw={},
    )

    result = Scheduler(scenario).run()
    station_order = [charge.bus_id for charge in result.stations["A"]]

    assert result.completed_buses == 10
    assert station_order == sorted(station_order)


def test_impossible_route_raises_clear_error() -> None:
    scenario = Scenario(
        name="impossible",
        weights=Weights(),
        route=Route(
            speed_kmph=60,
            nodes=[
                RouteNode("Start", 0, endpoint=True),
                RouteNode("A", 150, chargers=1),
                RouteNode("End", 300, endpoint=True),
            ],
        ),
        buses=[Bus("bus-01", "kpn", "forward", "19:00")],
        config=SchedulingConfig(battery_range_km=100, charge_minutes=25),
        raw={},
    )

    try:
        Scheduler(scenario).run()
    except ValueError as exc:
        assert "No feasible charging plan found" in str(exc)
    else:
        raise AssertionError("Expected impossible route to raise ValueError")


def test_reverse_direction_uses_reverse_route_order() -> None:
    scenario = Scenario.from_file("scenarios/scenario1.json")
    bus = next(bus for bus in scenario.buses if bus.id == "bus-KB-01")
    plan = Scheduler(scenario)._candidate_plans(bus)[0]

    assert [node.id for node in plan] == ["Kochi", "C", "A", "Bengaluru"]


def test_schedule_next_arrival_is_safe_after_final_node() -> None:
    scenario = Scenario.from_file("scenarios/scenario1.json")
    scheduler = Scheduler(scenario)
    bus = scenario.buses[0]
    runtime = BusRuntime(
        bus=bus,
        plan_nodes=[
            RouteNode("Bengaluru", 0, endpoint=True),
            RouteNode("Kochi", 540, endpoint=True),
        ],
        next_plan_index=2,
    )
    event_queue = []

    scheduler._schedule_next_arrival(event_queue, runtime, 0)

    assert event_queue == []
