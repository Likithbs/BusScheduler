# Bus Charging Scheduler

Python + Streamlit take-home assignment for scheduling electric bus charging across shared route stations.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

The app opens with a scenario dropdown. Pick any of the five bundled scenarios to see:

- the scenario input data
- each bus's charging plan and full charging timeline
- each station's charger order

## Project structure

```text
app.py
scheduler/
  engine.py
  events.py
  results.py
  rules/
    hard_rules.py
    soft_rules.py
  models/
    bus.py
    route.py
    scenario.py
    station.py
scenarios/
  scenario1.json
  scenario2.json
  scenario3.json
  scenario4.json
  scenario5.json
tests/
  test_scheduler.py
```

## Change a weight

Weights live in one obvious place: the scenario JSON.

```json
"weights": {
  "individual": 1.0,
  "operator": 2.0,
  "overall": 1.0
}
```

For example, increasing `operator` makes the soft-rule scorer care more about accumulated operator-level wait when choosing plans and station queue order.

## Add stations or chargers

Edit only the scenario data:

```json
{"id": "C", "distance": 320, "chargers": 3}
```

The engine builds station state from this data, so charger capacity changes do not require code changes.

## Tune search breadth

Candidate plan generation is bounded through scenario config:

```json
"config": {
  "max_extra_charges": 1,
  "max_candidate_plans": 64
}
```

`max_extra_charges` controls how many extra charging stops beyond the minimum feasible plan are considered. `max_candidate_plans` caps the number of candidate plans scored for each bus.

That cap is intentionally heuristic: it prevents exponential route-plan growth. On the supplied assessment route it is comfortably above the number of useful plans; on a much larger route it should be tuned upward or replaced with a stronger optimizer.

## Add a new rule

Hard rules implement `validate_plan`; soft rules affect scoring. A new hard rule can be added as a class and registered in the scheduler construction:

```python
class SkipClosedStationRule:
    name = "skip_closed_station"

    def __init__(self, closed_stations: set[str]) -> None:
        self.closed_stations = closed_stations

    def validate_plan(self, nodes, battery_range_km: float) -> None:
        for node in nodes[1:-1]:
            if node.id in self.closed_stations:
                raise ValueError(f"{node.id} is closed")
```

Then pass it with the existing rules. The engine does not need to be rewritten.

## Tests

```bash
python -m pytest
```
