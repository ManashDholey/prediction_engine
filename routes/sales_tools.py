from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from math import isfinite

from flask import Blueprint, abort, g, jsonify, request
from sqlalchemy import and_, insert, literal, select
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from platform_core.database import (
    audit_logs,
    customer_visit_locations,
    customers,
    priority_entries,
    product_categories,
    products,
    quality_reviews,
    rep_targets,
    roles,
    sales_activities,
    territories,
    territory_targets,
    user_territories,
    users,
    visit_plans,
)
from platform_core.security import db
from routes.business import scope
from routes.priorities import (
    allow,
    page_arguments,
    parse_date,
    ranked_entries,
    render,
    scoped_entries,
    settings,
)
from services.assistant_queries import QUERIES
from services.priority_data import (
    cutoff,
    freshness_warning,
    order_history,
    sales_events,
    utc_now,
)
from services.priority_generation import suppressed_customers
from services.priority_rules import (
    annual_sales,
    cross_sell,
    is_holdout,
    months_before,
    top_products,
)
from services.sales_planning import (
    build_visit_plan,
    forward_month,
    monthly_revenue,
    seasonal_forecast,
)
from services.sales_quality import ISSUE_TYPES, customer_warnings
from utils.http import json_object

bp = Blueprint("sales_tools", __name__, url_prefix="/api/v1")
ACTIVITY_KINDS = {"contact", "contacted", "call", "email", "meeting", "note"}


def request_day():
    raw = request.args.get("as_of_date")
    return parse_date(raw) if raw is not None else utc_now().date()


def body_fields(required, optional=()):
    payload = json_object()
    if not set(required) <= payload.keys() or payload.keys() - set(required) - set(
        optional
    ):
        abort(400, description="Missing or unknown input fields")
    return payload


def scoped_customer(connection, customer_id, *, lock=False):
    query = select(customers).where(scope(), customers.c.id == customer_id)
    row = (
        connection.execute(query.with_for_update() if lock else query)
        .mappings()
        .first()
    )
    if row is None:
        abort(404)
    return row


def upsert(connection, table, key, values):
    if connection.dialect.name == "mysql":
        statement = (
            mysql_insert(table)
            .values(**key, **values)
            .on_duplicate_key_update(**values)
        )
    else:
        statement = (
            sqlite_insert(table)
            .values(**key, **values)
            .on_conflict_do_update(
                index_elements=list(key),
                set_=values,
            )
        )
    connection.execute(statement)


def holdout_for(connection, customer_id, day):
    if g.user["role"] in {"admin", "analyst"}:
        return False
    assignment = connection.execute(
        select(priority_entries.c.holdout).where(
            priority_entries.c.customer_id == customer_id,
            priority_entries.c.as_of_date == day,
        )
    ).first()
    if assignment is not None:
        return assignment.holdout
    config = settings()
    if not config.holdout_enabled:
        return False
    prior = connection.execute(
        select(priority_entries.c.holdout)
        .where(
            priority_entries.c.customer_id == customer_id,
            priority_entries.c.as_of_date <= day,
            priority_entries.c.comparison_enabled.is_(True),
        )
        .order_by(priority_entries.c.as_of_date)
        .limit(1)
    ).first()
    return prior.holdout if prior else is_holdout(customer_id, config)


def cross_sell_results(connection, customer_id, day):
    config = settings()
    population = sales_events(connection, day)
    subjects = {item.id: item for item in population}
    if customer_id not in subjects:
        return []
    annual = {item.id: annual_sales(item, day, config) for item in population}
    categories = dict(
        connection.execute(
            select(product_categories.c.id, product_categories.c.name)
        ).all()
    )
    offers = cross_sell(
        subjects[customer_id],
        annual[customer_id],
        population,
        annual,
        categories,
        config,
    )
    offers.sort(
        key=lambda offer: (-Decimal(offer["estimated_value"]), offer["category_id"])
    )
    if offers:
        catalog = {
            row.id: dict(row._mapping)
            for row in connection.execute(
                select(products.c.id, products.c.name, products.c.sku).where(
                    products.c.id.in_({offer["product_id"] for offer in offers}),
                ),
            )
        }
        for offer in offers:
            offer["product"] = catalog.get(offer["product_id"])
    return offers


def brief_warnings(connection, customer_id, day):
    warnings = customer_warnings(connection, [customer_id], day)[customer_id]
    stale = freshness_warning(connection, day, settings())
    if stale:
        warnings.append(stale)
    return warnings


@bp.get("/customers/<int:customer_id>/cross-sell")
def customer_cross_sell(customer_id):
    day = request_day()
    limit, offset = page_arguments(settings())
    with db().connect() as connection:
        scoped_customer(connection, customer_id)
        offers = (
            []
            if holdout_for(connection, customer_id, day)
            else cross_sell_results(connection, customer_id, day)
        )
        warnings = brief_warnings(connection, customer_id, day)
        return jsonify(
            data=offers[offset : offset + limit],
            meta={
                "as_of_date": day.isoformat(),
                "currency": settings().currency,
                "limit": limit,
                "offset": offset,
                "data_warnings": warnings,
            },
        )


@bp.get("/customers/<int:customer_id>/brief")
def customer_brief(customer_id):
    day = request_day()
    limit, offset = page_arguments(settings())
    with db().connect() as connection:
        profile = scoped_customer(connection, customer_id)
        population = sales_events(connection, day, customers.c.id == customer_id)
        totals, _ = monthly_revenue(population)
        trend = [
            {
                "month": month.isoformat(),
                "net_revenue": f"{totals[month]:.2f}",
                "partial": month == day.replace(day=1)
                and day + timedelta(days=1) < forward_month(month),
            }
            for month in (
                months_before(day.replace(day=1), lag) for lag in range(11, -1, -1)
            )
        ]
        recent = order_history(connection, customer_id, day, limit)
        annual = annual_sales(population[0], day, settings())
        product_revenue = {
            product: amount for (_, product), amount in annual.products.items()
        }
        product_ids = top_products(product_revenue, limit)
        catalog = {
            row.id: row.name
            for row in connection.execute(
                select(products.c.id, products.c.name).where(
                    products.c.id.in_(product_ids)
                ),
            )
        }
        open_rows = (
            connection.execute(
                scoped_entries().where(
                    priority_entries.c.customer_id == customer_id,
                    priority_entries.c.as_of_date == day,
                    priority_entries.c.status == "new",
                )
            )
            .mappings()
            .all()
        )
        activities = connection.execute(
            select(
                sales_activities.c.id,
                sales_activities.c.kind,
                sales_activities.c.notes,
                sales_activities.c.created_at,
                sales_activities.c.user_id,
            )
            .where(
                sales_activities.c.customer_id == customer_id,
                sales_activities.c.created_at <= cutoff(day),
            )
            .order_by(
                sales_activities.c.created_at.desc(), sales_activities.c.id.desc()
            )
            .limit(limit)
            .offset(offset)
        )
        suggestion = (
            []
            if holdout_for(connection, customer_id, day)
            else cross_sell_results(connection, customer_id, day)
        )
        return jsonify(
            data={
                "profile": {
                    "id": profile["id"],
                    "name": profile["name"],
                    "territory_id": profile["territory_id"],
                    "sales_rep_id": profile["sales_rep_id"],
                },
                "as_of_date": day.isoformat(),
                "currency": settings().currency,
                "trend": trend,
                "recent_orders": [
                    dict(
                        item,
                        ordered_at=item["ordered_at"].isoformat(),
                        revenue=str(item["revenue"]),
                    )
                    for item in recent
                ],
                "usual_products": [
                    {
                        "id": product_id,
                        "name": catalog[product_id],
                        "net_revenue": f"{product_revenue[product_id]:.2f}",
                    }
                    for product_id in product_ids
                    if product_id in catalog
                ],
                "data_warnings": brief_warnings(connection, customer_id, day),
                "open_alerts": render(connection, open_rows),
                "suggestions": suggestion[:limit],
                "activities": [
                    dict(row._mapping, created_at=row.created_at.isoformat())
                    for row in activities
                ],
                "summary": f"{profile['name']} has {len(recent)} order(s) in this brief and {len(open_rows)} open priority alert(s).",
            }
        )


@bp.post("/customers/<int:customer_id>/activities")
def create_activity(customer_id):
    allow("sales_rep", "territory_manager", "admin")
    payload = body_fields(("kind",), ("notes",))
    kind, notes = payload["kind"], payload.get("notes")
    if not isinstance(kind, str) or kind not in ACTIVITY_KINDS:
        abort(400, description="Unknown activity kind")
    if notes is not None and (not isinstance(notes, str) or len(notes) > 2000):
        abort(400, description="Notes must contain at most 2000 characters")
    with db().begin() as connection:
        scoped_customer(connection, customer_id, lock=True)
        now = utc_now()
        activity_id = connection.execute(
            insert(sales_activities).values(
                customer_id=customer_id,
                user_id=g.user["id"],
                kind=kind,
                notes=notes,
                created_at=now,
            )
        ).inserted_primary_key[0]
        connection.execute(
            insert(audit_logs).values(
                user_id=g.user["id"],
                action="customer.activity_created",
                details={
                    "activity_id": activity_id,
                    "customer_id": customer_id,
                    "kind": kind,
                },
            )
        )
        return jsonify(
            data={
                "id": activity_id,
                "kind": kind,
                "notes": notes,
                "created_at": now.isoformat(),
            }
        ), 201


@bp.patch("/data-quality/issues/<int:issue_id>")
def review_issue(issue_id):
    allow("admin", "analyst")
    if not 1 <= issue_id <= len(ISSUE_TYPES):
        abort(404)
    payload = body_fields(("status",), ("note",))
    status, note = payload["status"], payload.get("note")
    if not isinstance(status, str) or status not in {"open", "reviewed", "resolved"}:
        abort(400, description="Invalid issue status")
    if note is not None and (not isinstance(note, str) or len(note) > 2000):
        abort(400, description="Note must contain at most 2000 characters")
    now = utc_now()
    with db().begin() as connection:
        upsert(
            connection,
            quality_reviews,
            {"id": issue_id},
            {
                "status": status,
                "note": note,
                "reviewed_by": g.user["id"],
                "reviewed_at": now,
            },
        )
        connection.execute(
            insert(audit_logs).values(
                user_id=g.user["id"],
                action="data_quality.reviewed",
                details={"issue_id": issue_id, "status": status, "note": note},
            )
        )
    return jsonify(
        data={
            "id": issue_id,
            "type": ISSUE_TYPES[issue_id - 1],
            "status": status,
            "note": note,
            "reviewed_by": g.user["id"],
            "reviewed_at": now.isoformat(),
        }
    )


def parse_month(value):
    try:
        if isinstance(value, str) and len(value) == 7:
            month = date.fromisoformat(value + "-01")
            if month.year >= 1900:
                return month
    except ValueError:
        pass
    abort(400, description="Month must be YYYY-MM")


def territory_access():
    if g.user["role"] == "territory_manager":
        return territories.c.id.in_(
            select(user_territories.c.territory_id).where(
                user_territories.c.user_id == g.user["id"],
            )
        )
    return True


@bp.post("/targets")
def save_target():
    allow("admin", "territory_manager")
    payload = body_fields(("scope", "subject_id", "month", "amount"))
    kind, subject_id = payload["scope"], payload["subject_id"]
    month = parse_month(payload["month"])
    if (
        kind not in ("rep", "territory")
        or type(subject_id) is not int
        or subject_id < 1
    ):
        abort(
            400,
            description="Expected a rep or territory target and a positive subject ID",
        )
    try:
        amount = Decimal(str(payload["amount"]))
        if (
            not amount.is_finite()
            or not 0 <= amount < 10**16
            or amount != amount.quantize(Decimal("0.01"))
        ):
            raise ValueError
    except (InvalidOperation, ValueError):
        abort(
            400,
            description="Amount must be nonnegative with at most two decimal places",
        )
    with db().begin() as connection:
        if kind == "rep":
            allow("admin")
            target, key = rep_targets, "rep_id"
            subject = (
                select(users.c.id)
                .join(roles)
                .where(users.c.id == subject_id, roles.c.name == "sales_rep")
            )
        else:
            target, key = territory_targets, "territory_id"
            subject = select(territories.c.id).where(
                territories.c.id == subject_id, territory_access()
            )
        if connection.scalar(subject) is None:
            abort(404)
        upsert(
            connection, target, {key: subject_id, "month": month}, {"amount": amount}
        )
    return jsonify(
        data={
            "scope": kind,
            "subject_id": subject_id,
            "month": month.isoformat()[:7],
            "amount": f"{amount:.2f}",
            "currency": settings().currency,
        }
    )


@bp.get("/forecasts")
def forecasts():
    day = request_day()
    raw_month = request.args.get("month")
    month = (
        parse_month(raw_month)
        if raw_month is not None
        else forward_month(day.replace(day=1))
    )
    limit, offset = page_arguments(settings())
    rep = select(rep_targets.c.rep_id.label("subject_id"), rep_targets.c.amount).where(
        rep_targets.c.month == month
    )
    territory = (
        select(
            territory_targets.c.territory_id.label("subject_id"),
            territory_targets.c.amount,
        )
        .join(
            territories,
        )
        .where(territory_targets.c.month == month, territory_access())
    )
    rep = rep.add_columns(literal("rep").label("scope"))
    territory = territory.add_columns(literal("territory").label("scope"))
    if g.user["role"] == "sales_rep":
        target_query = rep.where(rep_targets.c.rep_id == g.user["id"])
    elif g.user["role"] == "territory_manager":
        target_query = territory
    else:
        target_query = rep.union_all(territory)
    targets = target_query.subquery()
    with db().connect() as connection:
        data = []
        for row in connection.execute(
            select(targets)
            .order_by(targets.c.scope, targets.c.subject_id)
            .limit(limit)
            .offset(offset)
        ):
            column = (
                customers.c.sales_rep_id
                if row.scope == "rep"
                else customers.c.territory_id
            )
            population = sales_events(
                connection, day, and_(scope(), column == row.subject_id)
            )
            result = seasonal_forecast(population, month, day, row.amount, settings())
            data.append(dict(result, scope=row.scope, subject_id=row.subject_id))
        return jsonify(
            data=data,
            meta={
                "as_of_date": day.isoformat(),
                "month": month.isoformat()[:7],
                "currency": settings().currency,
                "limit": limit,
                "offset": offset,
            },
        )


def coordinates(payload):
    values = payload["latitude"], payload["longitude"]
    if not all(type(value) in (int, float) for value in values) or not (
        -90 <= values[0] <= 90
        and -180 <= values[1] <= 180
        and all(map(isfinite, values))
    ):
        abort(400, description="Invalid latitude or longitude")
    return values


@bp.patch("/customers/<int:customer_id>/visit-location")
def save_location(customer_id):
    allow("admin", "territory_manager", "sales_rep")
    payload = body_fields(("latitude", "longitude", "duration_minutes"))
    latitude, longitude = coordinates(payload)
    duration = payload["duration_minutes"]
    if (
        type(duration) is not int
        or not 1 <= duration <= settings().visit_max_work_minutes
    ):
        abort(400, description="Invalid visit duration")
    with db().begin() as connection:
        scoped_customer(connection, customer_id, lock=True)
        upsert(
            connection,
            customer_visit_locations,
            {"customer_id": customer_id},
            {
                "latitude": latitude,
                "longitude": longitude,
                "duration_minutes": duration,
            },
        )
    return jsonify(data=dict(payload, customer_id=customer_id))


@bp.post("/visit-plans")
def create_plan():
    allow("sales_rep")
    payload = body_fields(("latitude", "longitude", "work_minutes"), ("as_of_date",))
    origin = coordinates(payload)
    minutes = payload["work_minutes"]
    config = settings()
    if type(minutes) is not int or not 1 <= minutes <= config.visit_max_work_minutes:
        abort(400, description="Invalid working-day limit")
    day = (
        parse_date(payload["as_of_date"])
        if "as_of_date" in payload
        else utc_now().date()
    )
    with db().begin() as connection:
        hidden = suppressed_customers(connection, min(cutoff(day), utc_now()), config)
        location = customer_visit_locations
        candidates = (
            ranked_entries(day)
            .outerjoin(
                location, location.c.customer_id == priority_entries.c.customer_id
            )
            .add_columns(
                location.c.latitude,
                location.c.longitude,
                location.c.duration_minutes,
            )
            .where(priority_entries.c.status == "new")
        )
        # Select the configured top candidates after suppression.
        visible = [
            row
            for row in connection.execute(candidates).mappings()
            if row["customer_id"] not in hidden
        ]
        selected = visible[: config.visit_candidate_limit]
        plan = build_visit_plan(selected, origin, minutes, config.visit_speed_kmh)
        plan["excluded"].extend(
            {"customer_id": row["customer_id"], "reason": "outside_priority_limit"}
            for row in visible[config.visit_candidate_limit :]
        )
        plan["work_minutes"] = minutes
        plan_id = connection.execute(
            insert(visit_plans).values(
                rep_id=g.user["id"],
                as_of_date=day,
                plan=plan,
            )
        ).inserted_primary_key[0]
    return jsonify(
        data=dict(plan, id=plan_id, as_of_date=day.isoformat(), rep_id=g.user["id"])
    ), 201


@bp.get("/visit-plans/<int:plan_id>")
def get_plan(plan_id):
    query = select(visit_plans).where(visit_plans.c.id == plan_id)
    if g.user["role"] == "sales_rep":
        query = query.where(visit_plans.c.rep_id == g.user["id"])
    with db().connect() as connection:
        row = connection.execute(query).mappings().first()
        if row is None:
            abort(404)
        if g.user["role"] in {"territory_manager", "sales_rep"}:
            customer_ids = {
                item["customer_id"]
                for key in ("stops", "excluded")
                for item in row["plan"][key]
            }
            visible = set(
                connection.scalars(
                    select(customers.c.id).where(
                        scope(), customers.c.id.in_(customer_ids)
                    )
                )
            )
            if visible != customer_ids or (
                not customer_ids and g.user["role"] == "territory_manager"
            ):
                abort(404)
        return jsonify(
            data=dict(
                row["plan"],
                id=plan_id,
                as_of_date=row["as_of_date"].isoformat(),
                rep_id=row["rep_id"],
            )
        )


@bp.post("/assistant/ask")
def ask_data():
    if not settings().assistant_enabled:
        abort(404)
    payload = body_fields(("question",), ("as_of_date",))
    question = payload["question"]
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 300:
        abort(400, description="Question must contain 1 to 300 characters")
    day = (
        parse_date(payload["as_of_date"])
        if "as_of_date" in payload
        else utc_now().date()
    )
    prompt = " ".join(question.casefold().strip().removesuffix("?").split())
    query = QUERIES.get(prompt)
    if query is None:
        return jsonify(
            data={
                "answered": False,
                "message": "This question is outside the supported queries.",
                "supported_questions": sorted(
                    {
                        item.purpose
                        for item in QUERIES.values()
                        if g.user["role"] in item.roles
                    }
                ),
            }
        )
    allow(*query.roles)
    if payload.keys() - {"question"} - set(query.parameters):
        abort(400, description="Unsupported query parameters")
    with db().connect() as connection:
        result = query.execute(connection, scope(), day, settings().currency)
        return jsonify(data=dict(result, answered=True, as_of_date=day.isoformat()))
