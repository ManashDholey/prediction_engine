from calendar import monthrange
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta
from decimal import Decimal
from hashlib import sha256
from itertools import pairwise
from statistics import median

ZERO = Decimal(0)
CENT = Decimal("0.01")
TYPES = ("reorder_due", "declining_spend", "cross_sell")


def months_before(day, months):
    year, index = divmod(day.year * 12 + day.month - 1 - months, 12)
    month = index + 1
    return date(year, month, min(day.day, monthrange(year, month)[1]))


def total(events, start, end):
    return sum((event.amount for event in events if start <= event.day <= end), ZERO)


@dataclass(frozen=True)
class RevenueEvent:
    day: date
    product_id: int
    category_id: int
    amount: Decimal
    purchase: bool = True


@dataclass
class CustomerSales:
    id: int
    territory_id: int
    events: list[RevenueEvent] = field(default_factory=list)


def reorder_due(sales, day, config):
    dates = sorted(
        {event.day for event in sales.events if event.purchase and event.day <= day}
    )
    if len(dates) < config.reorder_orders:
        return None
    gap = Decimal(str(median((right - left).days for left, right in pairwise(dates))))
    elapsed = (day - dates[-1]).days
    if elapsed < gap * config.reorder_multiplier:
        return None
    start = dates[-1] - timedelta(days=config.annual_days - 1)
    value = total(sales.events, start, dates[-1])
    if value <= 0:
        return None
    return (
        value,
        {
            "usual_gap_days": float(gap),
            "days_since_last_order": elapsed,
            "last_order_date": dates[-1].isoformat(),
            "value_at_risk": str(value),
        },
        [
            f"Usually orders every {gap:g} days. Last order was {elapsed} days ago.",
            f"{value:,.2f} {config.currency} in net revenue through the last order.",
        ],
    )


def declining_spend(sales, day, config):
    earliest = min(
        (event.day for event in sales.events if event.purchase and event.day <= day),
        default=None,
    )
    if earliest is None:
        return None
    duration = timedelta(days=config.decline_days)
    start = day - duration + timedelta(days=1)
    lower = earliest > months_before(day, config.history_months)
    comparison_end = day - duration if lower else months_before(day, 12)
    comparison_start = start - duration if lower else months_before(start, 12)
    comparison = total(sales.events, comparison_start, comparison_end)
    recent = total(sales.events, start, day)
    if comparison <= 0 or comparison < config.minimum_base:
        return None
    difference = comparison - recent
    if difference <= 0 or difference < comparison * config.decline_fraction:
        return None
    percent = difference / comparison * 100
    period = "the preceding period" if lower else "the same period a year ago"
    return (
        difference,
        {
            "recent_revenue": str(recent),
            "comparison_revenue": str(comparison),
            "percent_decline": round(float(percent), 2),
            "lower_confidence": lower,
            "comparison_start": comparison_start.isoformat(),
            "comparison_end": comparison_end.isoformat(),
        },
        [
            f"{config.decline_days}-day net revenue fell {percent:.1f}% versus {period}.",
            f"{recent:,.2f} {config.currency} versus {comparison:,.2f} {config.currency}.",
        ],
    )


@dataclass
class AnnualSales:
    revenue: Decimal
    categories: dict
    products: dict
    purchased: set
    lookback_start: date
    lookback_end: date


def annual_sales(sales, day, config):
    categories = defaultdict(Decimal)
    products = defaultdict(Decimal)
    purchased = set()
    start = months_before(day, config.peer_lookback_months) + timedelta(days=1)
    for event in sales.events:
        if event.day > day:
            continue
        if event.day >= start:
            if event.purchase:
                purchased.add(event.category_id)
            categories[event.category_id] += event.amount
            products[(event.category_id, event.product_id)] += event.amount
    return AnnualSales(
        sum(categories.values(), ZERO), categories, products, purchased, start, day
    )


def top_products(totals, limit):
    ranked = sorted(totals.items(), key=lambda item: (-item[1], item[0]))
    return [product_id for product_id, value in ranked if value > 0][:limit]


def cross_sell(sales, annual, population, annual_by_id, category_names, config):
    if annual.revenue <= 0:
        return []
    candidates = [
        (abs(annual_by_id[other.id].revenue - annual.revenue), other.id)
        for other in population
        if other.id != sales.id and other.territory_id == sales.territory_id
    ]
    if len(candidates) < config.minimum_peers:
        return []
    band = config.peer_revenue_band
    while True:
        peers = [
            peer_id
            for difference, peer_id in candidates
            if difference <= annual.revenue * band
        ]
        if len(peers) >= config.minimum_peers:
            break
        if band == 1:
            peers = [
                peer_id for _, peer_id in sorted(candidates)[: config.minimum_peers]
            ]
            band = None
            break
        band = min(Decimal(1), band + config.peer_band_step)
    buyers = defaultdict(list)
    product_totals = defaultdict(lambda: defaultdict(Decimal))
    for peer in peers:
        peer_sales = annual_by_id[peer]
        for category, amount in peer_sales.categories.items():
            if category not in annual.purchased and amount > 0:
                buyers[category].append(amount)
        for (category, product), amount in peer_sales.products.items():
            if category not in annual.purchased and peer_sales.categories[category] > 0:
                product_totals[category][product] += amount
    offers = []
    for category, amounts in sorted(buyers.items()):
        adoption = Decimal(len(amounts)) / len(peers)
        if adoption < config.peer_adoption:
            continue
        products = top_products(product_totals[category], 1)
        if products:
            offers.append(
                {
                    "category_id": category,
                    "category": category_names[category],
                    "peer_count": len(peers),
                    "buyer_count": len(amounts),
                    "all_territories": False,
                    "revenue_band": str(band) if band is not None else None,
                    "peer_selection": "nearest" if band is None else "revenue_band",
                    "prevalence": float(adoption),
                    "lookback_start": annual.lookback_start.isoformat(),
                    "lookback_end": annual.lookback_end.isoformat(),
                    "product_id": products[0],
                    "estimated_value": str(median(amounts).quantize(CENT)),
                }
            )
    return offers


def is_holdout(customer_id, config):
    bucket = int.from_bytes(
        sha256(f"priority-list:{customer_id}".encode()).digest()[:8], "big"
    )
    return config.holdout_enabled and bucket < config.holdout_fraction * 2**64


def recommend(sales, day, config, annual, population, annual_by_id, category_names):
    figures = {}
    reasons = []
    types = []
    risk = ZERO
    score = ZERO
    for kind, rule, weight in (
        ("reorder_due", reorder_due, config.reorder_weight),
        ("declining_spend", declining_spend, config.decline_weight),
    ):
        result = rule(sales, day, config)
        if result:
            value, figures[kind], explanation = result
            types.append(kind)
            reasons.append(explanation)
            risk = max(risk, value)
            score = max(score, value * weight)

    product_ids = []
    if types:
        last_order = max(
            event.day for event in sales.events if event.purchase and event.day <= day
        )
        history = (
            annual
            if any(value > 0 for value in annual.products.values())
            else annual_sales(sales, last_order, config)
        )
        product_ids = top_products(
            {product: amount for (_, product), amount in history.products.items()},
            2,
        )
    offers = cross_sell(sales, annual, population, annual_by_id, category_names, config)
    expansion = sum((Decimal(offer["estimated_value"]) for offer in offers), ZERO)
    if offers:
        types.append("cross_sell")
        figures["cross_sell"] = offers
        best = max(offers, key=lambda offer: Decimal(offer["estimated_value"]))
        reasons.append(
            [
                f"{best['buyer_count']} of {best['peer_count']} similar customers bought {best['category']}.",
                f"Median annual spending among those buyers was {Decimal(best['estimated_value']):,.2f} {config.currency}.",
            ]
        )
        product_ids.extend(offer["product_id"] for offer in offers)
        score = max(score, expansion * config.expansion_weight)

    if not types:
        return None
    explanation = [items[0] for items in reasons]
    if len(explanation) == 1:
        explanation.append(reasons[0][1])
    return {
        "priority_score": score.quantize(Decimal("0.0001")),
        "value_at_risk": risk,
        "expansion_value": expansion,
        "snapshot": {
            "currency": config.currency,
            "types": types,
            "reasons": explanation,
            "confidence": "lower"
            if figures.get("declining_spend", {}).get("lower_confidence")
            else "standard",
            "figures": figures,
            "product_ids": list(dict.fromkeys(product_ids)),
        },
    }
