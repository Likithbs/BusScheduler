from __future__ import annotations


def parse_time(value: str) -> int:
    hours, minutes = [int(part) for part in value.split(":", 1)]
    return hours * 60 + minutes


def format_time(minutes: int | None) -> str:
    if minutes is None:
        return "-"
    minutes = minutes % (24 * 60)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"
