from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Bus:
    id: str
    operator: str
    direction: str
    departure: str

    @property
    def is_forward(self) -> bool:
        return self.direction.lower() in {"forward", "bengaluru_to_kochi", "bengaluru->kochi"}
