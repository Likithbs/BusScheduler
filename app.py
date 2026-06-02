from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from scheduler import Scenario, Scheduler
from scheduler.results import ScheduleResult
from scheduler.time_utils import format_time, parse_time


SCENARIO_DIR = Path(__file__).parent / "scenarios"


def scenario_files() -> list[Path]:
    return sorted(SCENARIO_DIR.glob("scenario*.json"))


@st.cache_data(show_spinner=False)
def load_scenario(path: str) -> Scenario:
    return Scenario.from_file(path)


@st.cache_data(show_spinner=False)
def run_schedule(path: str) -> ScheduleResult:
    return Scheduler(load_scenario(path)).run()


def buses_input_frame(scenario: Scenario) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Bus ID": bus.id,
                "Operator": bus.operator,
                "Direction": "Bengaluru to Kochi" if bus.is_forward else "Kochi to Bengaluru",
                "Departure": bus.departure,
            }
            for bus in scenario.buses
        ]
    )


def route_frame(scenario: Scenario) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "Node": node.id,
                "Distance from Bengaluru (km)": int(node.distance),
                "Chargers": node.chargers,
                "Endpoint": node.endpoint,
            }
            for node in scenario.route.nodes
        ]
    )


def bus_results_frame(result: ScheduleResult) -> pd.DataFrame:
    rows = []
    for bus in sorted(result.buses.values(), key=lambda item: (item.departure, item.bus_id)):
        charges = []
        for entry in bus.timeline:
            if entry.kind == "charge":
                charges.append(
                    f"{entry.station}: arrive {format_time(entry.arrival)}, "
                    f"start {format_time(entry.start)}, end {format_time(entry.end)}, "
                    f"wait {entry.wait_minutes}m"
                )
        rows.append(
            {
                "Bus ID": bus.bus_id,
                "Operator": bus.operator,
                "Direction": "Bengaluru to Kochi" if bus.direction == "forward" else "Kochi to Bengaluru",
                "Departure": format_time(bus.departure),
                "Charging plan": " -> ".join(bus.charging_plan),
                "Timeline": " | ".join(charges),
                "Total wait": f"{bus.total_wait_minutes} min",
                "Final arrival": format_time(bus.destination_arrival),
            }
        )
    return pd.DataFrame(rows)


def station_frame(result: ScheduleResult, station_id: str) -> pd.DataFrame:
    rows = []
    for index, charge in enumerate(result.stations.get(station_id, []), start=1):
        rows.append(
            {
                "Order": index,
                "Bus ID": charge.bus_id,
                "Operator": charge.operator,
                "Arrival": format_time(charge.arrival),
                "Charge start": format_time(charge.start),
                "Charge end": format_time(charge.end),
                "Wait": f"{charge.wait_minutes} min",
                "Charger": charge.charger_id,
            }
        )
    return pd.DataFrame(rows)


st.set_page_config(page_title="Bus Charging Scheduler", layout="wide")
st.title("Bus Charging Scheduler")

files = scenario_files()
selected = st.selectbox(
    "Scenario",
    options=files,
    format_func=lambda path: Scenario.from_file(path).name,
)

scenario = load_scenario(str(selected))
result = run_schedule(str(selected))

st.subheader("Scenario input")
left, right = st.columns([2, 1])
with left:
    st.dataframe(buses_input_frame(scenario), use_container_width=True, hide_index=True)
with right:
    st.dataframe(route_frame(scenario), use_container_width=True, hide_index=True)
    st.write(
        {
            "battery_range_km": scenario.config.battery_range_km,
            "charge_minutes": scenario.config.charge_minutes,
            "speed_kmph": scenario.route.speed_kmph,
            "weights": scenario.raw["weights"],
        }
    )

with st.expander("Raw scenario JSON"):
    st.json(scenario.raw)

st.subheader("Per-bus timetable")
st.dataframe(bus_results_frame(result), use_container_width=True, hide_index=True)

st.subheader("Per-station charging order")
tabs = st.tabs(list(result.stations.keys()))
for tab, station_id in zip(tabs, result.stations.keys()):
    with tab:
        frame = station_frame(result, station_id)
        if frame.empty:
            st.info("No buses charged at this station.")
        else:
            st.dataframe(frame, use_container_width=True, hide_index=True)
