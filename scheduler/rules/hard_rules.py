from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from scheduler.models.route import RouteNode


class HardRule(Protocol):
    name: str

    def validate_plan(self, nodes: list[RouteNode], battery_range_km: float) -> None:
        ...


@dataclass(frozen=True)
class RangeRule:
    name: str = "range"

    def validate_plan(self, nodes: list[RouteNode], battery_range_km: float) -> None:
        for left, right in zip(nodes, nodes[1:]):
            distance = abs(right.distance - left.distance)
            if distance > battery_range_km:
                raise ValueError(
                    f"Plan violates range: {left.id}->{right.id} is {distance:g} km, "
                    f"limit is {battery_range_km:g} km"
                )


@dataclass(frozen=True)
class RouteOrderRule:
    name: str = "route_order"

    def validate_plan(self, nodes: list[RouteNode], battery_range_km: float) -> None:
        distances = [node.distance for node in nodes]
        if distances != sorted(distances) and distances != sorted(distances, reverse=True):
            raise ValueError("Plan violates route order: stations must be monotonic with no backtracking")


@dataclass(frozen=True)
class ChargerCapacityRule:
    name: str = "charger_capacity"

    def validate_plan(self, nodes: list[RouteNode], battery_range_km: float) -> None:
        for node in nodes[1:-1]:
            if node.chargers < 1:
                raise ValueError(f"Plan uses station {node.id}, but it has no configured chargers")
