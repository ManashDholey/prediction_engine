"""Approved month-to-date queries. Each SQL aggregate returns a single scalar."""

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, time
from types import MappingProxyType

from sqlalchemy import and_, distinct, func, select

from platform_core.database import (
    order_items,
    orders,
    sale_amount,
    sale_lines,
    sales_returns,
)
from services.priority_data import cutoff, valid_line


def customer_count(connection, predicate, start, end):
    return connection.scalar(
        select(func.count(distinct(orders.c.customer_id)))
        .select_from(sale_lines)
        .where(
            predicate,
            valid_line,
            orders.c.ordered_at.between(start, end),
        )
    )


def net_revenue(connection, predicate, start, end):
    gross = (
        select(func.sum(sale_amount))
        .select_from(sale_lines)
        .where(
            predicate,
            valid_line,
            orders.c.ordered_at.between(start, end),
        )
    )
    refunds = (
        select(func.sum(sales_returns.c.refund_amount))
        .select_from(
            sale_lines.join(
                sales_returns,
                and_(
                    sales_returns.c.order_id == orders.c.id,
                    sales_returns.c.product_id == order_items.c.product_id,
                ),
            )
        )
        .where(
            predicate,
            valid_line,
            sales_returns.c.returned_at.between(start, end),
            orders.c.ordered_at <= sales_returns.c.returned_at,
        )
    )
    return (connection.scalar(gross) or 0) - (connection.scalar(refunds) or 0)


@dataclass(frozen=True)
class Query:
    metric: str
    purpose: str
    aggregate: Callable
    result_type: type
    roles: frozenset = frozenset({"admin", "analyst", "territory_manager", "sales_rep"})
    parameters: tuple = ("as_of_date",)
    max_days: int = 31
    max_rows: int = 1

    def execute(self, connection, predicate, day, currency):
        start = datetime.combine(day.replace(day=1), time.min)
        if (day - start.date()).days >= self.max_days:
            raise ValueError("Date range exceeds query limit")
        value = self.aggregate(connection, predicate, start, cutoff(day))
        result = {
            "metric": self.metric,
            "value": value,
            "from_date": start.date().isoformat(),
        }
        if self.result_type is str:
            result.update(value=f"{value:.2f}", currency=currency)
        if not isinstance(result["value"], self.result_type):
            raise TypeError("Unexpected aggregate type")
        return result


REVENUE = Query("net_revenue", "Revenue this month", net_revenue, str)
CUSTOMERS = Query(
    "customers_with_sales", "Customers with sales this month", customer_count, int
)
QUERIES = MappingProxyType(
    {
        REVENUE.purpose.lower(): REVENUE,
        "what is my revenue this month": REVENUE,
        CUSTOMERS.purpose.lower(): CUSTOMERS,
    }
)
