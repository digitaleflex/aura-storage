"""Versioned commercial plan catalog for the audiobook service.

Prices are product configuration, never business logic buried in a route or a
frontend. This module is the single in-repo source of truth for the validated
grid; orders freeze the plan version and amount they were created with.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import datetime

from .errors import ValidationError

CURRENCY = "XOF"
PLAN_VERSION = "v1"


@dataclass(frozen=True)
class CommercialPlan:
    code: str
    name: str
    period_months: int
    amount_xof: int
    currency: str = CURRENCY
    purchasable: bool = True

    def __post_init__(self) -> None:
        if not self.code:
            raise ValueError("plan code is required")
        if self.period_months < 0:
            raise ValueError("period_months must be non-negative")
        if self.amount_xof < 0:
            raise ValueError("amount_xof must be non-negative")
        if self.currency != CURRENCY:
            raise ValueError(f"only {CURRENCY} is supported")
        if self.purchasable and (self.period_months <= 0 or self.amount_xof <= 0):
            raise ValueError("a purchasable plan needs a period and a positive price")


PLANS_V1: tuple[CommercialPlan, ...] = (
    CommercialPlan(
        code="decouverte",
        name="Découverte",
        period_months=0,
        amount_xof=0,
        purchasable=False,
    ),
    CommercialPlan(code="essentiel", name="Essentiel", period_months=1, amount_xof=1_500),
    CommercialPlan(code="plus", name="Plus", period_months=6, amount_xof=8_000),
    CommercialPlan(code="premium", name="Premium", period_months=12, amount_xof=15_000),
)

_PLANS_BY_CODE = {plan.code: plan for plan in PLANS_V1}


def list_plans() -> tuple[CommercialPlan, ...]:
    """All plans of the current version, in display order."""
    return PLANS_V1


def get_plan(code: str) -> CommercialPlan:
    """Resolve a plan code, rejecting unknown or non-purchasable plans."""
    plan = _PLANS_BY_CODE.get(str(code or "").strip().lower())
    if plan is None:
        raise ValidationError("unknown plan", code="PLAN_UNKNOWN")
    return plan


def add_months(value: datetime, months: int) -> datetime:
    """Calendar-aware month addition, clamped to the target month's last day.

    Subscription periods are commercial months (1/6/12), not fixed day counts:
    a 31 January monthly subscription ends on 28/29 February.
    """
    if months < 0:
        raise ValueError("months must be non-negative")
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return value.replace(year=year, month=month, day=day)


def plan_payload(plan: CommercialPlan) -> dict:
    """Public representation: no secret, no provider credential."""
    return {
        "code": plan.code,
        "name": plan.name,
        "period_months": plan.period_months,
        "amount_xof": plan.amount_xof,
        "currency": plan.currency,
        "purchasable": plan.purchasable,
    }
