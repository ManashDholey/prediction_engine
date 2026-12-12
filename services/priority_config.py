import os
from dataclasses import dataclass, fields
from decimal import Decimal


@dataclass(frozen=True)
class PriorityConfig:
    forecast_backtest_months: int = 12
    visit_speed_kmh: int = 35
    visit_candidate_limit: int = 10
    visit_max_work_minutes: int = 720
    assistant_enabled: bool = False
    currency: str = "USD"
    reorder_orders: int = 4
    reorder_multiplier: Decimal = Decimal("1.5")
    annual_days: int = 365
    decline_days: int = 90
    decline_fraction: Decimal = Decimal("0.30")
    history_months: int = 15
    minimum_base: Decimal = Decimal(100)
    minimum_peers: int = 10
    peer_revenue_band: Decimal = Decimal("0.25")
    peer_adoption: Decimal = Decimal("0.40")
    reorder_weight: Decimal = Decimal(1)
    decline_weight: Decimal = Decimal(1)
    expansion_weight: Decimal = Decimal(1)
    contact_days: int = 7
    not_relevant_days: int = 90
    attribution_days: int = 30
    stale_days: int = 7
    default_limit: int = 10
    max_limit: int = 100
    holdout_enabled: bool = False
    holdout_fraction: Decimal = Decimal("0.10")

    @classmethod
    def from_environment(cls):
        values = {}
        for field in fields(cls):
            raw = os.environ.get(f"PRIORITY_{field.name.upper()}")
            if raw is None:
                continue
            if field.type is bool:
                if raw.lower() not in {"true", "false"}:
                    raise ValueError(f"{field.name} must be true or false")
                values[field.name] = raw.lower() == "true"
            else:
                values[field.name] = field.type(raw)
        return cls(**values)

    def __post_init__(self):
        fractions = {
            "decline_fraction",
            "peer_revenue_band",
            "peer_adoption",
            "holdout_fraction",
        }
        for field in fields(self):
            value = getattr(self, field.name)
            if isinstance(value, Decimal) and (
                not value.is_finite()
                or value < 0
                or (field.name in fractions and value > 1)
            ):
                raise ValueError(f"invalid {field.name}")
            if type(value) is int and value <= 0:
                raise ValueError(f"{field.name} must be positive")
        if (
            self.reorder_orders < 2
            or self.default_limit > self.max_limit
            or self.max_limit > 1000
            or self.forecast_backtest_months > 120
            or self.visit_candidate_limit > 100
            or self.visit_max_work_minutes > 1440
        ):
            raise ValueError("invalid reorder order count or list limits")
        if (
            len(self.currency) != 3
            or not self.currency.isascii()
            or not self.currency.isupper()
            or not self.currency.isalpha()
        ):
            raise ValueError("currency must be a three-letter uppercase code")
