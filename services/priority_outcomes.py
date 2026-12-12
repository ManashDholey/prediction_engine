from bisect import bisect_right
from collections import defaultdict
from datetime import datetime, time, timedelta
from decimal import Decimal

from sqlalchemy import func, select

from platform_core.database import customers, priority_entries, priority_status_history
from services.priority_data import observed_orders


def report(connection, customer_scope, now, config):
    entries = priority_entries
    changes = priority_status_history
    contacts = (
        select(
            entries.c.id,
            entries.c.customer_id,
            func.min(changes.c.changed_at).label("contacted_at"),
        )
        .join(changes, entries.c.id == changes.c.priority_id)
        .where(
            changes.c.status == "contacted",
            entries.c.holdout.is_(False),
            changes.c.changed_at <= now,
        )
        .group_by(entries.c.id, entries.c.customer_id)
        .order_by("contacted_at", entries.c.id)
    )
    visible = list(
        connection.execute(
            select(
                entries.c.id,
                entries.c.customer_id,
                entries.c.as_of_date,
                entries.c.status,
                entries.c.holdout,
                entries.c.comparison_enabled,
            )
            .join(customers)
            .where(customer_scope, entries.c.as_of_date <= now.date())
        )
    )
    visible_ids = {row.id for row in visible if not row.holdout}
    contacted_ids = set()
    timelines = defaultdict(list)
    contact_ids = defaultdict(list)
    start = now
    duration = timedelta(days=config.attribution_days)
    for priority_id, customer_id, contacted_at in connection.execute(contacts):
        if priority_id in visible_ids:
            contacted_ids.add(priority_id)
        timelines[customer_id].append(contacted_at)
        contact_ids[customer_id].append(priority_id)
        start = min(start, contacted_at)

    cohorts = {}
    # Compare first eligible recommendations with complete observation windows.
    # One customer contributes one window and remains in their original cohort.
    experiment = sorted(
        (row for row in visible if row.comparison_enabled),
        key=lambda row: (row.as_of_date, row.id),
    )
    if experiment:
        for row in experiment:
            window_start = datetime.combine(
                row.as_of_date + timedelta(days=1), time.min
            )
            window_end = window_start + duration
            if window_end <= now:
                cohorts.setdefault(
                    row.customer_id, (row.holdout, window_start, window_end)
                )
                start = min(start, window_start)

    influenced = Decimal(0)
    order_count = 0
    comparison = {
        True: {"customers": 0, "orders": 0, "observed_revenue": Decimal(0)},
        False: {"customers": 0, "orders": 0, "observed_revenue": Decimal(0)},
    }
    for holdout, _, _ in cohorts.values():
        comparison[holdout]["customers"] += 1
    if contacted_ids or cohorts:
        for _, customer_id, ordered_at, revenue in observed_orders(
            connection, start, now
        ):
            times = timelines.get(customer_id)
            if times:
                index = bisect_right(times, ordered_at - duration)
                if (
                    index < len(times)
                    and times[index] <= ordered_at
                    and contact_ids[customer_id][index] in visible_ids
                ):
                    influenced += revenue
                    order_count += 1
            cohort = cohorts.get(customer_id)
            if cohort:
                holdout, lower, upper = cohort
                if lower <= ordered_at < upper:
                    comparison[holdout]["orders"] += 1
                    comparison[holdout]["observed_revenue"] += revenue

    won = sum(row.id in contacted_ids and row.status == "won" for row in visible)
    result = {
        "priorities": len(visible_ids),
        "contacted": len(contacted_ids),
        "won": won,
        "contact_rate": len(contacted_ids) / len(visible_ids) if visible_ids else 0,
        "win_rate": won / len(contacted_ids) if contacted_ids else 0,
        "influenced_orders": order_count,
        "influenced_revenue": f"{influenced:.2f}",
        "currency": config.currency,
    }
    if config.holdout_enabled or experiment:
        for group in comparison.values():
            average = (
                group["observed_revenue"] / group["customers"]
                if group["customers"]
                else None
            )
            group["revenue_per_customer"] = (
                f"{average:.2f}" if average is not None else None
            )
            group["observed_revenue"] = f"{group['observed_revenue']:.2f}"
        result["comparison_group"] = {
            "holdout": comparison[True],
            "surfaced": comparison[False],
        }
    return result
