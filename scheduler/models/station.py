from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class ChargerSlot:
    charger_id: int
    available_at: int = 0


@dataclass
class StationState:
    station_id: str
    chargers: list[ChargerSlot]
    queue: list[str] = field(default_factory=list)

    @classmethod
    def with_capacity(cls, station_id: str, capacity: int) -> "StationState":
        return cls(station_id=station_id, chargers=[ChargerSlot(i + 1) for i in range(capacity)])

    def next_free_charger(self, at_minute: int) -> ChargerSlot | None:
        available = [charger for charger in self.chargers if charger.available_at <= at_minute]
        if not available:
            return None
        return min(available, key=lambda charger: (charger.available_at, charger.charger_id))
