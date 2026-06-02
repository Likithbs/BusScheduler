# Architecture

## Scheduler approach

The scheduler is an event-based simulation. The engine puts bus departures, station arrivals, charging completions, and destination arrivals into a priority queue ordered by time.

This is a good fit because the problem is naturally temporal: buses move, arrive, wait, charge, and unblock charger queues. A priority queue avoids `while True` loops and scales by processing only meaningful state transitions. It also leaves clear extension points for new events such as station outages, traffic changes, or maintenance windows.

## Data model

A scenario is the unit of configuration. It contains:

- `weights`: soft-rule weights for individual bus wait, operator smoothness, and overall network time.
- `config`: battery range, fixed charging duration, and candidate-plan search breadth.
- `route.nodes`: ordered route nodes with distance from the route origin, endpoint marker, and charger count.
- `buses`: bus id, operator, direction, and scheduled departure.

Outputs are represented separately as `ScheduleResult`, `BusResult`, `TimelineEntry`, and `StationCharge`. This keeps input data clean and makes the scheduler result easy to display or export.

## Rules

Hard rules validate feasibility:

- `RangeRule`: no leg between charges exceeds configured battery range.
- `ChargerCapacityRule`: planned charging stops must have chargers.
- `RouteOrderRule`: plans must move monotonically through the route with no backtracking.

Soft rules produce scores:

- plan scoring estimates wait and trip time before a bus starts
- station queue scoring decides which waiting bus gets the next charger
- weights come from JSON, not code

Lower score wins. Changing a weight changes behavior through configuration.

## Charging strategy

For each bus, the engine builds a directed acyclic graph of route nodes that are reachable within the configured battery range. It first computes the minimum required charge count with dynamic programming, then runs a bounded shortest-path style search for candidate plans within `max_extra_charges` of that minimum.

This avoids enumerating every station subset. With `N` charging stations, the feasibility pass is `O(N^2)` over reachable node pairs, and the candidate search is bounded by `max_candidate_plans` from scenario config.

The bound is a practical heuristic, not a mathematical guarantee that the globally best plan is always included. The search returns the best candidates according to path charge count, route distance, and deterministic path ordering before soft-rule scoring. For the assessment's 4 charging stations this is more than enough. For a production network with dozens of stations, I would replace this with a rolling-horizon optimizer or keep a larger k-shortest-path frontier scored directly by expected charger contention.

On the current 540 km route with 240 km range, common two-stop plans are:

- forward: `B`, `D`
- backward: `C`, `A`

The scheduler can choose different feasible plans when contention makes another plan score better.

## Fairness

Station queues are rescored whenever a charger becomes free. Individual wait time is favored so long-waiting buses move up. Operator fairness uses a rolling recent-wait window from `operator_fairness_window_minutes` rather than lifetime accumulated wait; this avoids permanently boosting one operator because it had a bad early run.

Queue selection currently recomputes dynamic priority over the station's waiting list. That keeps the fairness calculation accurate as time and operator windows change. It is still `O(N)` per charger assignment because the queue is a list. For very large station queues, this should become a per-station heap with lazy priority refresh.

## Future changes anticipated

Multiple chargers per station: already supported by the `chargers` field on each route node. Changing `C` from `1` to `3` is a JSON edit.

New operators: operators are strings on buses. No enum or code change is needed.

More stations: add nodes with distances and charger counts to `route.nodes`. Candidate planning and route ordering use the list from JSON.

Multiple routes: the current `Scenario` has one route. The same engine can be lifted to route-per-bus by adding a route id on each bus and a `routes` map in JSON; events and rules remain the same.

Different battery capacities: `battery_range_km` is currently scenario-level. If fleet types differ, add `battery_range_km` to bus or vehicle type config and have `RangeRule` receive the bus-specific value.

Variable charging times: `charge_minutes` is config-driven today. To vary by station or vehicle, move it to station or vehicle type data and compute duration at `BUS_ARRIVES_STATION`.

Priority buses: add a soft rule that lowers queue score for priority buses, driven by a `priority` field on buses.

Electricity pricing: add station time-window pricing to JSON and a soft rule that adds charging-cost penalty to the plan score.

Driver shift constraints: add driver shift windows to bus config and a hard rule that rejects plans whose destination arrival exceeds the limit.

Station outages: add outage windows to station config and a hard rule or event type that blocks starts during closed periods.

Dynamic traffic speeds: add speed profiles by segment and time window. The event simulation already asks the route for travel time, so this belongs behind the route travel-time calculation.

Maintenance windows: model them like station outages with resource-unavailable windows.

Express buses skipping stations: add allowed or disallowed station lists per bus. A hard rule can reject plans using skipped stations.

Battery degradation: add bus-specific usable range or degradation factor. The range rule remains the enforcement point.

Different vehicle types: add a vehicle type table with range, charge time, and operator policy. Buses reference vehicle type ids.

Hundreds or thousands of buses: event processing scales with the number of bus movements and charging actions. Charger queues are local to stations, so contention is isolated instead of creating a global bottleneck.

## Known limitations

This is a custom heuristic scheduler, not a global optimizer. `_choose_plan()` scores candidate plans using the charger and queue state visible at bus departure. Later arrivals can make that estimate stale, so the chosen route may be suboptimal in high-contention cases.

Candidate search is bounded by `max_candidate_plans`. This prevents exponential blow-up but can miss a plan that would score better after queue contention is considered.

Plans are fixed at departure. A production scheduler would add dynamic replanning when station queues change materially.

Battery is represented as range between full charges, not as continuous state of charge. Partial charging, battery degradation, charger power curves, and vehicle-specific energy consumption would need richer vehicle state.

Charging is fixed-duration and to-full. Real operations often charge only enough to reach the next useful station.

Station failures and traffic changes are anticipated as future event/rule types, but they are not implemented in this submission.

## Assumptions

- All buses depart fully charged.
- Bengaluru and Kochi are endpoints with slow chargers outside this scheduling problem.
- Travel speed is constant at `speed_kmph` from the scenario.
- Charging always fills the battery to full.
- Buses may use more than the minimum number of charges when `max_extra_charges` allows it.
- The current implementation chooses plans online as buses depart using known charger state at that moment; it is a defensible operational policy, not a full offline optimizer.
