from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class RouteNode:
    id: str
    distance: float
    chargers: int = 0
    endpoint: bool = False


@dataclass(frozen=True)
class Route:
    nodes: list[RouteNode]
    speed_kmph: float

    @property
    def charging_nodes(self) -> list[RouteNode]:
        return [node for node in self.nodes if not node.endpoint and node.chargers > 0]

    @property
    def total_distance(self) -> float:
        return max(node.distance for node in self.nodes)

    def ordered_nodes_for_direction(self, direction: str) -> list[RouteNode]:
        if direction.lower() in {"forward", "bengaluru_to_kochi", "bengaluru->kochi"}:
            return list(self.nodes)
        return list(reversed(self.nodes))

    def distance_between(self, from_node: RouteNode, to_node: RouteNode) -> float:
        return abs(to_node.distance - from_node.distance)

    def travel_minutes(self, distance_km: float) -> int:
        return round((distance_km / self.speed_kmph) * 60)
