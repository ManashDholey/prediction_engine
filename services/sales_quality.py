from collections import Counter

from sqlalchemy import func, or_, select

from platform_core.database import (
    customers,
    ingestion_jobs,
    order_items,
    orders,
    quality_reviews,
)
from services.priority_data import cutoff, quality_issues

ISSUE_TYPES = (
    "possible_duplicate_customers",
    "invalid_order_lines",
    "orders_without_lines",
    "rejected_lines_with_invalid_quantity_or_price",
    "future_orders",
    "stale_sales_data",
    "no_sales_data",
    "failed_imports",
)
ISSUE_IDS = {kind: number for number, kind in enumerate(ISSUE_TYPES, 1)}


def reviewed_issues(connection, day, config):
    issues = quality_issues(connection, day, config)
    failed = connection.scalar(
        select(func.count())
        .select_from(ingestion_jobs)
        .where(
            ingestion_jobs.c.status.in_(("failed", "completed_with_errors")),
            ingestion_jobs.c.created_at <= cutoff(day),
        )
    )
    issues.append({"type": "failed_imports", "count": failed})
    reviews = {row.id: row for row in connection.execute(select(quality_reviews))}
    for issue in issues:
        issue_id = ISSUE_IDS[issue["type"]]
        review = reviews.get(issue_id)
        issue.update(
            id=issue_id,
            status=review.status if review else "open",
            note=review.note if review else None,
            reviewed_by=review.reviewed_by if review else None,
            reviewed_at=review.reviewed_at.isoformat() if review else None,
        )
    return issues


def customer_warnings(connection, customer_ids, day):
    if not customer_ids:
        return {}
    normalize = lambda name: " ".join(name.casefold().split())
    names = {
        row.id: normalize(row.name)
        for row in connection.execute(select(customers.c.id, customers.c.name))
    }
    duplicate_counts = Counter(names.values())
    warnings = {customer_id: [] for customer_id in customer_ids}
    for customer_id in customer_ids:
        if duplicate_counts[names.get(customer_id)] > 1:
            warnings[customer_id].append(
                {
                    "type": "possible_duplicate_customers",
                    "message": "This customer name may be duplicated.",
                }
            )
    checks = (
        ("future_orders", orders.c.ordered_at > cutoff(day)),
        (
            "invalid_order_lines",
            select(order_items.c.id)
            .where(
                order_items.c.order_id == orders.c.id,
                or_(
                    order_items.c.quantity <= 0,
                    order_items.c.quantity.is_(None),
                    order_items.c.unit_price < 0,
                    order_items.c.unit_price.is_(None),
                ),
            )
            .exists(),
        ),
        (
            "orders_without_lines",
            ~select(order_items.c.id)
            .where(order_items.c.order_id == orders.c.id)
            .exists(),
        ),
    )
    for kind, condition in checks:
        affected = (
            select(orders.c.customer_id, func.count().label("count"))
            .where(
                orders.c.customer_id.in_(customer_ids),
                condition,
            )
            .group_by(orders.c.customer_id)
        )
        for customer_id, count in connection.execute(affected):
            warnings[customer_id].append({"type": kind, "count": count})
    return warnings
