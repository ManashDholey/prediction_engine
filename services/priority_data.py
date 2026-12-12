from collections import Counter
from datetime import UTC, datetime, time
from decimal import Decimal

from sqlalchemy import and_, case, false, func, or_, select, true

from platform_core.database import (
    customers,
    ingestion_errors,
    ingestion_jobs,
    order_items,
    orders,
    products,
    sale_amount,
    sale_lines,
    sales_returns,
)
from services.priority_rules import CustomerSales, RevenueEvent


def utc_now():
    # MySQL DATETIME stores seconds and can round fractional timestamps forward.
    return datetime.now(UTC).replace(tzinfo=None, microsecond=0)


def cutoff(day):
    return datetime.combine(day, time.max)


valid_line = and_(order_items.c.quantity > 0, order_items.c.unit_price >= 0)


ALL_CUSTOMERS = true()


def sales_events(connection, day, customer_filter=ALL_CUSTOMERS):
    population = {
        row.id: CustomerSales(row.id, row.territory_id)
        for row in connection.execute(
            select(customers.c.id, customers.c.territory_id).where(customer_filter)
        )
    }
    if not population:
        return []
    eligible = customers.c.id.in_(select(customers.c.id).where(customer_filter))
    sales = (
        select(
            orders.c.customer_id,
            orders.c.ordered_at,
            order_items.c.product_id,
            products.c.category_id,
            sale_amount.label("amount"),
            true(),
        )
        .select_from(sale_lines.join(products))
        .where(
            orders.c.ordered_at <= cutoff(day),
            eligible,
            valid_line,
        )
    )
    returns_join = (
        sales_returns.join(orders)
        .join(
            order_items,
            and_(
                order_items.c.order_id == sales_returns.c.order_id,
                order_items.c.product_id == sales_returns.c.product_id,
            ),
        )
        .join(products)
    )
    refunds = (
        select(
            orders.c.customer_id,
            sales_returns.c.returned_at,
            sales_returns.c.product_id,
            products.c.category_id,
            -sales_returns.c.refund_amount,
            false(),
        )
        .select_from(returns_join.join(customers))
        .where(
            sales_returns.c.returned_at <= cutoff(day),
            orders.c.ordered_at <= cutoff(day),
            sales_returns.c.returned_at >= orders.c.ordered_at,
            eligible,
            valid_line,
        )
    )
    for (
        customer_id,
        timestamp,
        product,
        category,
        amount,
        purchase,
    ) in connection.execute(sales.union_all(refunds)):
        population[customer_id].events.append(
            RevenueEvent(timestamp.date(), product, category, Decimal(amount), purchase)
        )
    return list(population.values())


def freshness_warning(connection, day, config):
    end = cutoff(day)
    latest_order, latest_line = connection.execute(
        select(
            func.max(orders.c.ordered_at),
            func.max(case((order_items.c.created_at <= end, order_items.c.created_at))),
        )
        .select_from(sale_lines)
        .where(orders.c.ordered_at <= end, valid_line)
    ).one()
    if latest_order is None:
        return {
            "type": "no_sales_data",
            "message": "No sales orders with valid line items are available.",
        }

    latest_ingestion = connection.scalar(
        select(func.max(ingestion_jobs.c.created_at)).where(
            ingestion_jobs.c.created_at <= end,
            ingestion_jobs.c.status.in_(
                ("completed", "completed_with_errors", "failed")
            ),
            ingestion_jobs.c.details["accepted"].as_integer() > 0,
        )
    )
    latest_return = connection.scalar(
        select(func.max(sales_returns.c.created_at))
        .select_from(
            sales_returns.join(orders),
        )
        .where(
            sales_returns.c.created_at <= end,
            sales_returns.c.returned_at <= end,
            orders.c.ordered_at <= end,
        )
    )
    latest = max(
        value
        for value in (latest_order, latest_line, latest_ingestion, latest_return)
        if value is not None
    )
    days = (day - latest.date()).days
    if days >= config.stale_days:
        return {
            "type": "stale_sales_data",
            "days_since_last_update": days,
            "last_update_date": latest.date().isoformat(),
            "last_order_date": latest_order.date().isoformat(),
            "message": f"The latest recorded sales update is {days} days old.",
        }
    return None


def quality_issues(connection, day, config):
    names = Counter(
        " ".join(name.casefold().split())
        for name in connection.scalars(select(customers.c.name))
    )
    missing_or_invalid = or_(
        order_items.c.quantity.is_(None),
        order_items.c.quantity <= 0,
        order_items.c.unit_price.is_(None),
        order_items.c.unit_price < 0,
    )
    count = connection.scalar(
        select(func.count()).select_from(order_items).where(missing_or_invalid)
    )
    empty_orders = connection.scalar(
        select(func.count())
        .select_from(orders)
        .where(
            ~select(order_items.c.id)
            .where(order_items.c.order_id == orders.c.id)
            .exists(),
        )
    )
    future = connection.scalar(
        select(func.count())
        .select_from(orders)
        .where(orders.c.ordered_at > cutoff(day))
    )
    rejected = connection.scalar(
        select(func.count())
        .select_from(ingestion_errors)
        .where(
            ingestion_errors.c.created_at <= cutoff(day),
            ingestion_errors.c.message.like("Invalid fields:%"),
            or_(
                ingestion_errors.c.message.contains("quantity"),
                ingestion_errors.c.message.contains("unit_price"),
            ),
        )
    )
    issues = [
        {
            "type": "possible_duplicate_customers",
            "count": sum(count for count in names.values() if count > 1),
        },
        {"type": "invalid_order_lines", "count": count},
        {"type": "orders_without_lines", "count": empty_orders},
        {"type": "rejected_lines_with_invalid_quantity_or_price", "count": rejected},
        {"type": "future_orders", "count": future},
    ]
    warning = freshness_warning(connection, day, config)
    if warning:
        issues.append(warning)
    return issues


def order_amounts():
    return (
        select(
            orders.c.id.label("order_id"),
            orders.c.customer_id,
            orders.c.ordered_at,
            func.sum(sale_amount).label("revenue"),
        )
        .select_from(sale_lines)
        .where(valid_line)
        .group_by(orders.c.id, orders.c.customer_id, orders.c.ordered_at)
    )


def order_history(connection, customer_id, day, limit=None):
    query = order_amounts().where(
        orders.c.customer_id == customer_id, orders.c.ordered_at <= cutoff(day)
    )
    amounts = query.subquery()
    refund = (
        select(func.sum(sales_returns.c.refund_amount))
        .where(
            sales_returns.c.order_id == amounts.c.order_id,
            sales_returns.c.returned_at >= amounts.c.ordered_at,
            sales_returns.c.returned_at <= cutoff(day),
        )
        .correlate(amounts)
        .scalar_subquery()
    )
    return [
        dict(row)
        for row in connection.execute(
            select(
                amounts.c.order_id,
                amounts.c.ordered_at,
                (amounts.c.revenue - func.coalesce(refund, 0)).label("revenue"),
            )
            .order_by(amounts.c.ordered_at.desc(), amounts.c.order_id.desc())
            .limit(limit)
        ).mappings()
    ]


def observed_orders(connection, start, end):
    amounts = (
        order_amounts()
        .where(orders.c.ordered_at >= start, orders.c.ordered_at <= end)
        .subquery()
    )
    refunds = (
        select(func.sum(sales_returns.c.refund_amount))
        .where(
            sales_returns.c.order_id == amounts.c.order_id,
            sales_returns.c.returned_at >= amounts.c.ordered_at,
            sales_returns.c.returned_at <= end,
        )
        .correlate(amounts)
        .scalar_subquery()
    )
    return connection.execute(
        select(
            amounts.c.order_id,
            amounts.c.customer_id,
            amounts.c.ordered_at,
            (amounts.c.revenue - func.coalesce(refunds, 0)).label("revenue"),
        ).order_by(amounts.c.ordered_at, amounts.c.order_id)
    )
