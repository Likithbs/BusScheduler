from __future__ import annotations

import heapq
import itertools
from dataclasses import dataclass

from scheduler.events import Event, EventType
from scheduler.models.bus import Bus
from scheduler.models.route import RouteNode
from scheduler.models.scenario import Scenario
from scheduler.models.station import StationState
from scheduler.results import BusResult, ScheduleResult, StationCharge, TimelineEntry
from scheduler.rules.hard_rules import ChargerCapacityRule, HardRule, RangeRule, RouteOrderRule
from scheduler.rules.soft_rules import SoftRuleScorer
from scheduler.time_utils import parse_time


@dataclass
class BusRuntime:
    bus: Bus
    plan_nodes: list[RouteNode]
    next_plan_index: int = 1
    station_arrivals: dict[str, int] | None = None

    def __post_init__(self) -> None:
        if self.station_arrivals is None:
            self.station_arrivals = {}


class Scheduler:
    def __init__(
        self,
        scenario: Scenario,
        hard_rules: list[HardRule] | None = None,
        soft_scorer: SoftRuleScorer | None = None,
    ) -> None:
        self.scenario = scenario
        self.hard_rules = hard_rules or [RangeRule(), ChargerCapacityRule(), RouteOrderRule()]
        self.soft_scorer = soft_scorer or SoftRuleScorer(scenario.weights)
        self._sequence = itertools.count()

    def run(self) -> ScheduleResult:
        event_queue: list[Event] = []
        runtimes: dict[str, BusRuntime] = {}
        operator_wait_history: dict[str, list[tuple[int, int]]] = {}
        station_states = {
            node.id: StationState.with_capacity(node.id, node.chargers)
            for node in self.scenario.route.charging_nodes
        }
        station_records: dict[str, list[StationCharge]] = {
            node.id: [] for node in self.scenario.route.charging_nodes
        }
        bus_results = {
            bus.id: BusResult(
                bus_id=bus.id,
                operator=bus.operator,
                direction=bus.direction,
                departure=parse_time(bus.departure),
            )
            for bus in self.scenario.buses
        }

        for bus in self.scenario.buses:
            heapq.heappush(
                event_queue,
                Event(parse_time(bus.departure), next(self._sequence), EventType.BUS_DEPARTURE, bus.id),
            )

        buses_by_id = {bus.id: bus for bus in self.scenario.buses}

        while event_queue:
            event = heapq.heappop(event_queue)
            bus = buses_by_id[event.bus_id]

            if event.event_type == EventType.BUS_DEPARTURE:
                self._prune_operator_wait_history(operator_wait_history, event.time)
                plan = self._choose_plan(
                    bus,
                    event.time,
                    station_states,
                    self._recent_operator_wait(operator_wait_history, event.time),
                )
                runtimes[bus.id] = BusRuntime(bus=bus, plan_nodes=plan)
                bus_results[bus.id].charging_plan = [node.id for node in plan[1:-1]]
                self._schedule_next_arrival(event_queue, runtimes[bus.id], event.time)

            elif event.event_type == EventType.BUS_ARRIVES_STATION:
                runtime = runtimes[bus.id]
                station_id = event.station_id or ""
                runtime.station_arrivals[station_id] = event.time
                station_states[station_id].queue.append(bus.id)
                self._try_start_charging(
                    station_id,
                    event.time,
                    event_queue,
                    runtimes,
                    station_states,
                    bus_results,
                    station_records,
                    operator_wait_history,
                )

            elif event.event_type == EventType.BUS_ENDS_CHARGING:
                runtime = runtimes[bus.id]
                self._schedule_next_arrival(event_queue, runtime, event.time)
                self._try_start_charging(
                    event.station_id or "",
                    event.time,
                    event_queue,
                    runtimes,
                    station_states,
                    bus_results,
                    station_records,
                    operator_wait_history,
                )

            elif event.event_type == EventType.BUS_ARRIVES_DESTINATION:
                bus_results[bus.id].destination_arrival = event.time
                destination = runtimes[bus.id].plan_nodes[-1].id
                bus_results[bus.id].timeline.append(
                    TimelineEntry(kind="arrive", station=destination, arrival=event.time)
                )

        total_wait = sum(result.total_wait_minutes for result in bus_results.values())
        completed = sum(1 for result in bus_results.values() if result.destination_arrival is not None)
        return ScheduleResult(
            scenario_name=self.scenario.name,
            buses=bus_results,
            stations=station_records,
            total_wait_minutes=total_wait,
            completed_buses=completed,
        )

    def _choose_plan(
        self,
        bus: Bus,
        departure_minute: int,
        station_states: dict[str, StationState],
        recent_operator_wait: dict[str, int],
    ) -> list[RouteNode]:
        candidates = self._candidate_plans(bus)
        scored = [
            (
                self._estimate_plan_score(
                    bus,
                    plan,
                    departure_minute,
                    station_states,
                    recent_operator_wait,
                ),
                len(plan),
                [node.id for node in plan],
                plan,
            )
            for plan in candidates
        ]
        scored.sort(key=lambda item: (item[0], item[1], item[2]))
        return scored[0][3]

    def _candidate_plans(self, bus: Bus) -> list[list[RouteNode]]:
        ordered_nodes = self.scenario.route.ordered_nodes_for_direction(bus.direction)
        candidate_nodes = [ordered_nodes[0], *[node for node in ordered_nodes[1:-1] if node.chargers > 0], ordered_nodes[-1]]
        min_charges = self._minimum_charge_count(candidate_nodes)

        if min_charges is None:
            raise ValueError(f"No feasible charging plan found for {bus.id}")

        max_charges = min_charges + self.scenario.config.max_extra_charges
        plans: list[list[RouteNode]] = []
        frontier: list[tuple[int, float, tuple[str, ...], int, list[RouteNode]]] = [
            (0, 0.0, (candidate_nodes[0].id,), 0, [candidate_nodes[0]])
        ]

        while frontier and len(plans) < self.scenario.config.max_candidate_plans:
            charge_count, distance, path_ids, index, path = heapq.heappop(frontier)
            if charge_count > max_charges:
                continue

            current = candidate_nodes[index]
            if current.endpoint and index == len(candidate_nodes) - 1:
                plans.append(path)
                continue

            for next_index in range(index + 1, len(candidate_nodes)):
                next_node = candidate_nodes[next_index]
                leg_distance = self.scenario.route.distance_between(current, next_node)
                if leg_distance > self.scenario.config.battery_range_km:
                    continue
                next_charge_count = charge_count + (0 if next_node.endpoint else 1)
                if next_charge_count > max_charges:
                    continue
                heapq.heappush(
                    frontier,
                    (
                        next_charge_count,
                        distance + leg_distance,
                        (*path_ids, next_node.id),
                        next_index,
                        [*path, next_node],
                    ),
                )

        valid_plans = []
        for plan in plans:
            for rule in self.hard_rules:
                rule.validate_plan(plan, self.scenario.config.battery_range_km)
            valid_plans.append(plan)
        return valid_plans

    def _minimum_charge_count(self, nodes: list[RouteNode]) -> int | None:
        infinity = len(nodes) + 1
        minimum_charges = [infinity] * len(nodes)
        minimum_charges[0] = 0

        for index, node in enumerate(nodes):
            if minimum_charges[index] == infinity:
                continue
            for next_index in range(index + 1, len(nodes)):
                next_node = nodes[next_index]
                leg_distance = self.scenario.route.distance_between(node, next_node)
                if leg_distance > self.scenario.config.battery_range_km:
                    continue
                next_charge = 0 if next_node.endpoint else 1
                minimum_charges[next_index] = min(
                    minimum_charges[next_index],
                    minimum_charges[index] + next_charge,
                )

        return None if minimum_charges[-1] == infinity else minimum_charges[-1]

    def _estimate_plan_score(
        self,
        bus: Bus,
        plan: list[RouteNode],
        departure_minute: int,
        station_states: dict[str, StationState],
        recent_operator_wait: dict[str, int],
    ) -> float:
        now = departure_minute
        expected_wait = 0
        for left, right in zip(plan, plan[1:]):
            now += self.scenario.route.travel_minutes(self.scenario.route.distance_between(left, right))
            if not right.endpoint:
                station = station_states[right.id]
                charger_available = min(charger.available_at for charger in station.chargers)
                queued_batches = len(station.queue) // max(1, len(station.chargers))
                expected_start = max(now, charger_available) + queued_batches * self.scenario.config.charge_minutes
                expected_wait += max(0, expected_start - now)
                now = expected_start + self.scenario.config.charge_minutes
        return self.soft_scorer.plan_score(
            expected_wait=expected_wait,
            total_trip_minutes=now - departure_minute,
            operator_wait_so_far=recent_operator_wait,
            bus=bus,
            charge_count=len(plan) - 2,
        )

    def _schedule_next_arrival(
        self,
        event_queue: list[Event],
        runtime: BusRuntime,
        from_time: int,
    ) -> None:
        if runtime.next_plan_index >= len(runtime.plan_nodes):
            return

        current_node = runtime.plan_nodes[runtime.next_plan_index - 1]
        next_node = runtime.plan_nodes[runtime.next_plan_index]
        travel = self.scenario.route.travel_minutes(self.scenario.route.distance_between(current_node, next_node))
        arrival = from_time + travel
        if next_node.endpoint:
            event_type = EventType.BUS_ARRIVES_DESTINATION
        else:
            event_type = EventType.BUS_ARRIVES_STATION
        heapq.heappush(
            event_queue,
            Event(arrival, next(self._sequence), event_type, runtime.bus.id, next_node.id),
        )
        runtime.next_plan_index += 1

    def _try_start_charging(
        self,
        station_id: str,
        now: int,
        event_queue: list[Event],
        runtimes: dict[str, BusRuntime],
        station_states: dict[str, StationState],
        bus_results: dict[str, BusResult],
        station_records: dict[str, list[StationCharge]],
        operator_wait_history: dict[str, list[tuple[int, int]]],
    ) -> None:
        station = station_states[station_id]
        while station.queue:
            charger = station.next_free_charger(now)
            if charger is None:
                return

            recent_operator_wait = self._recent_operator_wait(operator_wait_history, now)
            best_index, bus_id = min(
                enumerate(station.queue),
                key=lambda queued_item: self.soft_scorer.queue_priority(
                    runtimes[queued_item[1]].bus,
                    runtimes[queued_item[1]].station_arrivals[station_id],
                    now,
                    recent_operator_wait,
                ),
            )
            station.queue.pop(best_index)
            runtime = runtimes[bus_id]
            bus = runtime.bus
            arrival = runtime.station_arrivals[station_id]
            wait = max(0, now - arrival)
            end = now + self.scenario.config.charge_minutes
            charger.available_at = end
            operator_wait_history.setdefault(bus.operator, []).append((now, wait))
            bus_results[bus_id].total_wait_minutes += wait

            entry = TimelineEntry(
                kind="charge",
                station=station_id,
                arrival=arrival,
                start=now,
                end=end,
                wait_minutes=wait,
                charger_id=charger.charger_id,
            )
            bus_results[bus_id].timeline.append(entry)
            station_records[station_id].append(
                StationCharge(
                    station=station_id,
                    bus_id=bus.id,
                    operator=bus.operator,
                    arrival=arrival,
                    start=now,
                    end=end,
                    wait_minutes=wait,
                    charger_id=charger.charger_id,
                )
            )
            heapq.heappush(
                event_queue,
                Event(end, next(self._sequence), EventType.BUS_ENDS_CHARGING, bus_id, station_id),
            )

    def _recent_operator_wait(
        self,
        operator_wait_history: dict[str, list[tuple[int, int]]],
        now: int,
    ) -> dict[str, int]:
        cutoff = now - self.scenario.config.operator_fairness_window_minutes
        return {
            operator: sum(wait for minute, wait in waits if minute >= cutoff)
            for operator, waits in operator_wait_history.items()
        }

    def _prune_operator_wait_history(
        self,
        operator_wait_history: dict[str, list[tuple[int, int]]],
        now: int,
    ) -> None:
        window = self.scenario.config.operator_fairness_window_minutes
        for operator, waits in operator_wait_history.items():
            cutoff = now - window
            operator_wait_history[operator] = [(minute, wait) for minute, wait in waits if minute >= cutoff]
