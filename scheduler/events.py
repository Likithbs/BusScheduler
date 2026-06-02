from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class EventType(str, Enum):
    BUS_DEPARTURE = "bus_departure"
    BUS_ARRIVES_STATION = "bus_arrives_station"
    BUS_ENDS_CHARGING = "bus_ends_charging"
    BUS_ARRIVES_DESTINATION = "bus_arrives_destination"


@dataclass(order=True, frozen=True)
class Event:
    time: int
    sequence: int
    event_type: EventType = field(compare=False)
    bus_id: str = field(compare=False)
    station_id: str | None = field(default=None, compare=False)
