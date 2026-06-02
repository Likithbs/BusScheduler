from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from scheduler.models.bus import Bus
from scheduler.models.route import Route, RouteNode


@dataclass(frozen=True)
class Weights:
    individual: float = 1.0
    operator: float = 1.0
    overall: float = 1.0

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "Weights":
        return cls(
            individual=float(data.get("individual", 1.0)),
            operator=float(data.get("operator", 1.0)),
            overall=float(data.get("overall", 1.0)),
        )


@dataclass(frozen=True)
class SchedulingConfig:
    battery_range_km: float
    charge_minutes: int
    max_extra_charges: int = 1
    max_candidate_plans: int = 64
    operator_fairness_window_minutes: int = 180


@dataclass(frozen=True)
class Scenario:
    name: str
    weights: Weights
    route: Route
    buses: list[Bus]
    config: SchedulingConfig
    raw: dict[str, Any]

    @classmethod
    def from_file(cls, path: str | Path) -> "Scenario":
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
        nodes = [
            RouteNode(
                id=node["id"],
                distance=float(node["distance"]),
                chargers=int(node.get("chargers", 0)),
                endpoint=bool(node.get("endpoint", False)),
            )
            for node in raw["route"]["nodes"]
        ]
        config = raw.get("config", {})
        return cls(
            name=raw["name"],
            weights=Weights.from_dict(raw.get("weights", {})),
            route=Route(nodes=nodes, speed_kmph=float(raw["route"].get("speed_kmph", 60))),
            buses=[Bus(**bus) for bus in raw["buses"]],
            config=SchedulingConfig(
                battery_range_km=float(config.get("battery_range_km", 240)),
                charge_minutes=int(config.get("charge_minutes", 25)),
                max_extra_charges=int(config.get("max_extra_charges", 1)),
                max_candidate_plans=int(config.get("max_candidate_plans", 64)),
                operator_fairness_window_minutes=int(config.get("operator_fairness_window_minutes", 180)),
            ),
            raw=raw,
        )
