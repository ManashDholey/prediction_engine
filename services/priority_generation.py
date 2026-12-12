from datetime import timedelta

from sqlalchemy import insert, select, update

from platform_core.database import (
    priority_entries,
    priority_lock,
    priority_runs,
    priority_status_history,
    product_categories,
    sales_activities,
)
from services.priority_data import cutoff, freshness_warning, sales_events, utc_now
from services.priority_rules import annual_sales, is_holdout, recommend


def suppressed_customers(connection, when, config):
    change = priority_status_history
    entries = priority_entries
    first_contact = when - timedelta(days=config.contact_days)
    recent_dismissal = when - timedelta(days=config.not_relevant_days)
    changes = (
        select(
            entries.c.customer_id,
            change.c.status,
            change.c.changed_at,
            change.c.snooze_until,
        )
        .join(entries, entries.c.id == change.c.priority_id)
        .where(
            change.c.changed_at <= when,
        )
        .order_by(change.c.changed_at.desc(), change.c.id.desc())
    )
    suppressed = set(
        connection.scalars(
            select(sales_activities.c.customer_id).where(
                sales_activities.c.created_at.between(first_contact, when),
                sales_activities.c.kind.in_(
                    ("contact", "contacted", "call", "email", "meeting")
                ),
            )
        )
    )
    seen = set()
    for customer_id, status, changed_at, snooze_until in connection.execute(changes):
        if (
            (status == "contacted" and changed_at >= first_contact)
            or (status == "not_relevant" and changed_at >= recent_dismissal)
            or (
                customer_id not in seen
                and status == "snoozed"
                and snooze_until
                and snooze_until > when.date()
            )
        ):
            suppressed.add(customer_id)
        seen.add(customer_id)
    return suppressed


def serialize_generation(connection):
    # A singleton write serializes generation across processes and DB dialects.
    result = connection.execute(
        update(priority_lock).where(priority_lock.c.id == 1).values(id=1)
    )
    if result.rowcount != 1:
        raise RuntimeError(
            "priority generation lock is missing; apply Alembic migrations"
        )


def generate(database, day, config):
    with database.begin() as connection:
        run_id = connection.execute(
            insert(priority_runs).values(
                as_of_date=day,
                status="running",
            )
        ).inserted_primary_key[0]
    try:
        with database.begin() as connection:
            serialize_generation(connection)
            when = min(cutoff(day), utc_now())
            suppressed = suppressed_customers(connection, when, config)
            existing = set(
                connection.scalars(
                    select(priority_entries.c.customer_id).where(
                        priority_entries.c.as_of_date == day,
                    )
                )
            )
            warnings = []
            warning = freshness_warning(connection, day, config)
            if warning:
                warnings.append(warning)
            categories = dict(
                connection.execute(
                    select(product_categories.c.id, product_categories.c.name)
                ).all()
            )
            population = sales_events(connection, day)
            annual = {
                sales.id: annual_sales(sales, day, config) for sales in population
            }
            comparison_assignments = {}
            if config.holdout_enabled:
                previous_assignments = (
                    select(
                        priority_entries.c.customer_id,
                        priority_entries.c.holdout,
                    )
                    .where(priority_entries.c.comparison_enabled.is_(True))
                    .order_by(
                        priority_entries.c.as_of_date,
                        priority_entries.c.id,
                    )
                )
                for customer_id, holdout in connection.execute(previous_assignments):
                    comparison_assignments.setdefault(customer_id, holdout)
            pending = []
            for sales in population:
                if sales.id in existing or sales.id in suppressed:
                    continue
                values = recommend(
                    sales, day, config, annual[sales.id], population, annual, categories
                )
                if values:
                    holdout = config.holdout_enabled and comparison_assignments.get(
                        sales.id,
                        is_holdout(sales.id, config),
                    )
                    pending.append(
                        dict(
                            values,
                            as_of_date=day,
                            customer_id=sales.id,
                            status="new",
                            holdout=holdout,
                            comparison_enabled=config.holdout_enabled,
                        )
                    )
            if pending:
                connection.execute(insert(priority_entries), pending)
            counts = {
                "customers": len(population),
                "created": len(pending),
                "existing": len(existing),
                "suppressed": len(suppressed),
                "holdouts_created": sum(row["holdout"] for row in pending),
            }
            connection.execute(
                update(priority_runs)
                .where(priority_runs.c.id == run_id)
                .values(
                    status="succeeded",
                    counts=counts,
                    finished_at=utc_now(),
                    data_warnings=warnings,
                )
            )
    except Exception as error:
        with database.begin() as connection:
            connection.execute(
                update(priority_runs)
                .where(priority_runs.c.id == run_id)
                .values(
                    status="failed",
                    counts={"created": 0},
                    error=f"{type(error).__name__}: {str(error)[:400]}",
                    finished_at=utc_now(),
                )
            )
        raise
    return {
        "id": run_id,
        "as_of_date": day.isoformat(),
        "status": "succeeded",
        "counts": counts,
    }


def latest_warnings(connection, day, config):
    result = connection.scalar(
        select(priority_runs.c.data_warnings)
        .where(
            priority_runs.c.as_of_date == day,
            priority_runs.c.status == "succeeded",
        )
        .order_by(priority_runs.c.finished_at.desc(), priority_runs.c.id.desc())
        .limit(1)
    )
    if result is not None:
        return result
    warning = freshness_warning(connection, day, config)
    return [warning] if warning else []
