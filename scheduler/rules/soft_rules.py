from __future__ import annotations

from dataclasses import dataclass

from scheduler.models.bus import Bus
from scheduler.models.scenario import Weights


@dataclass
class SoftRuleScorer:
    weights: Weights

    def plan_score(
        self,
        expected_wait: int,
        total_trip_minutes: int,
        operator_wait_so_far: dict[str, int],
        bus: Bus,
        charge_count: int,
    ) -> float:
        individual = expected_wait
        operator = operator_wait_so_far.get(bus.operator, 0)
        overall = total_trip_minutes + charge_count
        return (
            self.weights.individual * individual
            + self.weights.operator * operator
            + self.weights.overall * overall
        )

    def queue_priority(
        self,
        bus: Bus,
        station_arrival: int,
        now: int,
        operator_wait_so_far: dict[str, int],
    ) -> tuple[float, int, str]:
        current_wait = max(0, now - station_arrival)
        score = (
            -self.weights.individual * current_wait
            - self.weights.operator * operator_wait_so_far.get(bus.operator, 0)
            + self.weights.overall * station_arrival
        )
        return (score, station_arrival, bus.id)
