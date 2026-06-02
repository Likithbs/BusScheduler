from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class TimelineEntry:
    kind: str
    station: str
    arrival: int
    start: int | None = None
    end: int | None = None
    wait_minutes: int = 0
    charger_id: int | None = None


@dataclass
class BusResult:
    bus_id: str
    operator: str
    direction: str
    departure: int
    destination_arrival: int | None = None
    charging_plan: list[str] = field(default_factory=list)
    total_wait_minutes: int = 0
    timeline: list[TimelineEntry] = field(default_factory=list)


@dataclass
class StationCharge:
    station: str
    bus_id: str
    operator: str
    arrival: int
    start: int
    end: int
    wait_minutes: int
    charger_id: int


@dataclass
class ScheduleResult:
    scenario_name: str
    buses: dict[str, BusResult]
    stations: dict[str, list[StationCharge]]
    total_wait_minutes: int
    completed_buses: int

    @property
    def max_wait_minutes(self) -> int:
        waits = [bus.total_wait_minutes for bus in self.buses.values()]
        return max(waits) if waits else 0
