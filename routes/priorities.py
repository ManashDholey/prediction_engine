from datetime import date
from itertools import islice

from flask import Blueprint, abort, current_app, g, jsonify, request
from sqlalchemy import insert, select, update

from platform_core.database import (
    audit_logs,
    customers,
    priority_entries,
    priority_status_history,
    products,
)
from platform_core.security import db
from routes.business import scope
from services.priority_data import order_history, utc_now
from services.priority_generation import (
    generate,
    latest_warnings,
    serialize_generation,
    suppressed_customers,
)
from services.priority_outcomes import report
from services.priority_rules import TYPES
from services.sales_quality import customer_warnings, reviewed_issues
from utils.http import json_object

bp = Blueprint("priorities", __name__, url_prefix="/api/v1")
statuses = {"new", "contacted", "won", "lost", "not_relevant", "snoozed"}


def settings():
    return current_app.config["PRIORITY_SETTINGS"]


def allow(*roles):
    if g.user["role"] not in roles:
        abort(403)


def parse_date(raw, *, allow_future=False):
    if not isinstance(raw, str):
        abort(400, description="Provide a valid ISO date in YYYY-MM-DD format")
    try:
        value = date.fromisoformat(raw)
        if (
            raw != value.isoformat()
            or value.year < 1900
            or (not allow_future and value > utc_now().date())
        ):
            raise ValueError
        return value
    except ValueError:
        abort(400, description="Provide a valid ISO date in YYYY-MM-DD format")


def scoped_entries():
    query = (
        select(priority_entries, customers.c.name.label("customer_name"))
        .join_from(priority_entries, customers)
        .where(scope())
    )
    if g.user["role"] in {"sales_rep", "territory_manager"}:
        query = query.where(priority_entries.c.holdout.is_(False))
    return query


def checked_entry(connection, priority_id, *, lock=False):
    query = scoped_entries().where(priority_entries.c.id == priority_id)
    row = (
        connection.execute(query.with_for_update() if lock else query)
        .mappings()
        .first()
    )
    if row is None:
        abort(404)
    return row


def render(connection, rows):
    product_ids = {item for row in rows for item in row["snapshot"]["product_ids"]}
    catalog = {}
    if product_ids:
        catalog = {
            item["id"]: dict(item)
            for item in connection.execute(
                select(products.c.id, products.c.name, products.c.sku).where(
                    products.c.id.in_(product_ids),
                )
            ).mappings()
        }
    warnings = {}
    affected = {}
    data = []
    for row in rows:
        day = row["as_of_date"]
        if day not in warnings:
            warnings[day] = latest_warnings(connection, day, settings())
            affected[day] = customer_warnings(
                connection,
                {item["customer_id"] for item in rows if item["as_of_date"] == day},
                day,
            )
        snapshot = row["snapshot"]
        data.append(
            {
                "id": row["id"],
                "as_of_date": day.isoformat(),
                "customer_id": row["customer_id"],
                "customer_name": row["customer_name"],
                "types": snapshot["types"],
                "priority_score": str(row["priority_score"]),
                "value_at_risk": str(row["value_at_risk"]),
                "expansion_value": str(row["expansion_value"]),
                "currency": snapshot["currency"],
                "confidence": snapshot["confidence"],
                "reasons": snapshot["reasons"],
                "figures": snapshot["figures"],
                "suggested_products": [
                    catalog[product]
                    for product in snapshot["product_ids"]
                    if product in catalog
                ],
                "status": row["status"],
                "data_warnings": warnings[day] + affected[day][row["customer_id"]],
            }
        )
    return data


def page_arguments(config):
    try:
        limit = int(request.args.get("limit", config.default_limit))
        offset = int(request.args.get("offset", 0))
        if not 1 <= limit <= config.max_limit or not 0 <= offset < 2**63 - limit:
            raise ValueError
    except ValueError:
        abort(
            400,
            description=f"Limit must be an integer from 1 to {config.max_limit} and offset must be a nonnegative integer",
        )
    return limit, offset


def ranked_entries(day, kind=None):
    query = scoped_entries().where(priority_entries.c.as_of_date == day)
    if kind is not None:
        query = query.where(
            priority_entries.c.snapshot["figures"][kind].as_string().is_not(None),
        )
    return query.order_by(
        priority_entries.c.priority_score.desc(),
        priority_entries.c.customer_id,
    )


def priority_page(connection, rows, day, limit, offset):
    return jsonify(
        data=render(connection, rows),
        meta={
            "as_of_date": day.isoformat(),
            "limit": limit,
            "offset": offset,
            "data_warnings": latest_warnings(connection, day, settings()),
        },
    )


def priority_list():
    config = settings()
    kind = request.args.get("type")
    if kind is not None and kind not in TYPES:
        abort(400, description="Unknown priority type")
    limit, offset = page_arguments(config)
    now = utc_now()
    with db().connect() as connection:
        suppressed = suppressed_customers(connection, now, config)
        visible = (
            row
            for row in connection.execute(ranked_entries(now.date(), kind)).mappings()
            if row["customer_id"] not in suppressed
        )
        page = list(islice(visible, offset, offset + limit))
        return priority_page(connection, page, now.date(), limit, offset)


def alert_list(kind):
    limit, offset = page_arguments(settings())
    raw_day = request.args.get("as_of_date")
    day = parse_date(raw_day) if raw_day is not None else utc_now().date()
    with db().connect() as connection:
        query = ranked_entries(day, kind).limit(limit).offset(offset)
        rows = connection.execute(query).mappings().all()
        return priority_page(connection, rows, day, limit, offset)


@bp.get("/alerts/reorder-due")
def reorder_alerts():
    return alert_list("reorder_due")


@bp.get("/alerts/declining-spend")
def declining_spend_alerts():
    return alert_list("declining_spend")


@bp.get("/my/priorities")
def my_priorities():
    allow("sales_rep")
    return priority_list()


@bp.get("/team/priorities")
def team_priorities():
    allow("territory_manager")
    return priority_list()


@bp.get("/priorities/<int:priority_id>")
def detail(priority_id):
    with db().connect() as connection:
        row = checked_entry(connection, priority_id)
        result = render(connection, [row])[0]
        result["order_history"] = [
            dict(
                item,
                ordered_at=item["ordered_at"].isoformat(),
                revenue=str(item["revenue"]),
            )
            for item in order_history(connection, row["customer_id"], row["as_of_date"])
        ]
        history = (
            select(
                priority_status_history.c.status,
                priority_status_history.c.reason,
                priority_status_history.c.notes,
                priority_status_history.c.snooze_until,
                priority_status_history.c.changed_by,
                priority_status_history.c.changed_at,
            )
            .where(priority_status_history.c.priority_id == priority_id)
            .order_by(
                priority_status_history.c.changed_at,
                priority_status_history.c.id,
            )
        )
        result["status_history"] = [
            dict(
                item,
                changed_at=item["changed_at"].isoformat(),
                snooze_until=item["snooze_until"].isoformat()
                if item["snooze_until"]
                else None,
            )
            for item in connection.execute(history).mappings()
        ]
    return jsonify(data=result)


@bp.patch("/priorities/<int:priority_id>")
def change_status(priority_id):
    allow("sales_rep", "territory_manager")
    payload = json_object()
    if set(payload) - {"status", "reason", "notes", "snooze_until"}:
        abort(400, description="Unknown status input field")
    status = payload.get("status")
    reason = payload.get("reason")
    notes = payload.get("notes")
    if not isinstance(status, str) or status not in statuses:
        abort(400, description="Invalid status")
    if not isinstance(reason, str) or not reason.strip() or len(reason.strip()) > 255:
        abort(400, description="Reason must contain 1 to 255 characters")
    if notes is not None and (not isinstance(notes, str) or len(notes) > 2000):
        abort(400, description="Notes must contain at most 2000 characters")
    snooze_until = None
    if status == "snoozed":
        snooze_until = parse_date(payload.get("snooze_until"), allow_future=True)
        if snooze_until <= utc_now().date():
            abort(400, description="Snooze date must be in the future")
    elif "snooze_until" in payload:
        abort(400, description="Snooze date requires snoozed status")

    with db().begin() as connection:
        if connection.dialect.name == "sqlite":
            serialize_generation(connection)
        row = checked_entry(connection, priority_id, lock=True)
        now = utc_now()
        connection.execute(
            update(priority_entries)
            .where(priority_entries.c.id == priority_id)
            .values(status=status)
        )
        connection.execute(
            insert(priority_status_history).values(
                priority_id=priority_id,
                status=status,
                reason=reason.strip(),
                notes=notes,
                snooze_until=snooze_until,
                changed_by=g.user["id"],
                changed_at=now,
            )
        )
        connection.execute(
            insert(audit_logs).values(
                user_id=g.user["id"],
                action="priority.status_changed",
                details={
                    "priority_id": priority_id,
                    "previous_status": row["status"],
                    "status": status,
                },
            )
        )
        result = render(connection, [dict(row, status=status)])[0]
    return jsonify(data=result)


@bp.get("/reports/priority-outcomes")
def outcomes():
    with db().connect() as connection:
        return jsonify(data=report(connection, scope(), utc_now(), settings()))


@bp.get("/data-quality/issues")
def issues():
    allow("admin", "analyst")
    with db().connect() as connection:
        raw_day = request.args.get("as_of_date")
        day = parse_date(raw_day) if raw_day is not None else utc_now().date()
        limit, offset = page_arguments(settings())
        return jsonify(
            data=reviewed_issues(connection, day, settings())[offset : offset + limit],
            meta={"as_of_date": day.isoformat(), "limit": limit, "offset": offset},
        )


@bp.post("/admin/priorities/generate")
def manual_generate():
    allow("admin")
    payload = json_object() if request.get_data() else {}
    if set(payload) - {"as_of_date"}:
        abort(400, description="Unknown generation input field")
    day = parse_date(payload.get("as_of_date", utc_now().date().isoformat()))
    return jsonify(data=generate(db(), day, settings())), 201
