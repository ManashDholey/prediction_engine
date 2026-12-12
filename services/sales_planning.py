from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from math import asin, cos, radians, sin, sqrt
from statistics import mean

from services.priority_rules import months_before

ZERO = Decimal(0)


def monthly_revenue(population):
    totals = defaultdict(Decimal)
    first_month = None
    for customer in population:
        for event in customer.events:
            month = event.day.replace(day=1)
            totals[month] += event.amount
            first_month = min(first_month, month) if first_month else month
    return totals, first_month


def forward_month(month):
    return (month.replace(day=28) + timedelta(days=4)).replace(day=1)


def seasonal_forecast(population, month, as_of, target, config):
    totals, first_month = monthly_revenue(population)
    # Only completed months prior to both the forecast and the evaluation date are eligible.
    training_end = min(month, as_of.replace(day=1))
    prior = months_before(month, 12)
    result = {
        "method": "seasonal_naive",
        "target": f"{target:.2f}",
        "forecast": None,
        "range": None,
        "gap_to_target": None,
        "backtest_mae": None,
        "backtest_months": 0,
    }
    if first_month is None or not first_month <= prior < training_end:
        return dict(result, reason="insufficient_seasonal_history")
    errors = []
    for lag in range(config.forecast_backtest_months, 0, -1):
        test_month = months_before(training_end, lag)
        source = months_before(test_month, 12)
        if source >= first_month:
            errors.append(abs(totals[test_month] - totals[source]))
    prediction = max(ZERO, totals[prior])
    error = mean(errors) if errors else None
    return dict(
        result,
        forecast=f"{prediction:.2f}",
        gap_to_target=f"{prediction - target:.2f}",
        range={
            "low": f"{max(ZERO, prediction - error):.2f}",
            "high": f"{prediction + error:.2f}",
        }
        if error is not None
        else None,
        backtest_mae=f"{error:.2f}" if error is not None else None,
        backtest_months=len(errors),
    )


def distance_km(origin, destination):
    lat1, lon1 = map(radians, origin)
    lat2, lon2 = map(radians, destination)
    chord = (
        sin((lat2 - lat1) / 2) ** 2
        + cos(lat1) * cos(lat2) * sin((lon2 - lon1) / 2) ** 2
    )
    return 6371.0088 * 2 * asin(sqrt(min(1, max(0, chord))))


def build_visit_plan(candidates, origin, work_minutes, speed):
    remaining = []
    excluded = []
    for candidate in candidates:
        if candidate["latitude"] is None:
            excluded.append(
                {"customer_id": candidate["customer_id"], "reason": "missing_location"}
            )
        else:
            remaining.append(candidate)
    stops = []
    elapsed = 0.0
    total_distance = 0.0
    current = origin
    while remaining:
        distances = []
        for candidate in remaining:
            destination = (float(candidate["latitude"]), float(candidate["longitude"]))
            distance = distance_km(current, destination)
            distances.append(
                (
                    distance,
                    -candidate["priority_score"],
                    candidate["customer_id"],
                    candidate,
                    destination,
                )
            )
        distance, _, customer_id, candidate, destination = min(
            distances, key=lambda item: item[:3]
        )
        remaining.remove(candidate)
        travel = distance * 60 / speed
        visit = candidate["duration_minutes"]
        if elapsed + travel + visit > work_minutes:
            excluded.append({"customer_id": customer_id, "reason": "working_day_limit"})
            continue
        elapsed += travel + visit
        total_distance += distance
        current = destination
        stops.append(
            {
                "customer_id": customer_id,
                "priority_id": candidate["id"],
                "priority_score": str(candidate["priority_score"]),
                "distance_from_previous_km": round(distance, 3),
                "travel_minutes": round(travel, 2),
                "visit_minutes": visit,
                "elapsed_minutes": round(elapsed, 2),
            }
        )
    return {
        "stops": stops,
        "excluded": excluded,
        "estimated_distance_km": round(total_distance, 3),
        "estimated_minutes": round(elapsed, 2),
        "distance_method": "straight_line_estimate",
    }
