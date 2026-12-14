"""Versioned commercial plan catalogue for the portal (ported from audiobook).

Prices are product configuration, never business logic buried in a route or a
template. Orders freeze the plan version, period and amount they were created
with, so changing this grid never changes what an existing order is worth.
Timestamps are epoch seconds (UTC), like every other catalogue table.
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import UTC, datetime

CURRENCY = "XOF"
PLAN_VERSION = "v1"


class UnknownPlanError(ValueError):
    """The plan code is not part of the current catalogue."""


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
        if self.period_months < 0 or self.amount_xof < 0:
            raise ValueError("period and amount must be non-negative")
        if self.currency != CURRENCY:
            raise ValueError(f"only {CURRENCY} is supported")
        if self.purchasable and (self.period_months <= 0 or self.amount_xof <= 0):
            raise ValueError("a purchasable plan needs a period and a positive price")


PLANS_V1: tuple[CommercialPlan, ...] = (
    CommercialPlan(code="decouverte", name="Découverte", period_months=0,
                   amount_xof=0, purchasable=False),
    CommercialPlan(code="essentiel", name="Essentiel", period_months=1, amount_xof=1_500),
    CommercialPlan(code="plus", name="Plus", period_months=6, amount_xof=8_000),
    CommercialPlan(code="premium", name="Premium", period_months=12, amount_xof=15_000),
)

_PLANS_BY_CODE = {plan.code: plan for plan in PLANS_V1}


def list_plans() -> tuple[CommercialPlan, ...]:
    return PLANS_V1


def get_plan(code: str) -> CommercialPlan:
    plan = _PLANS_BY_CODE.get(str(code or "").strip().lower())
    if plan is None:
        raise UnknownPlanError("unknown plan")
    return plan


def add_months(epoch: int, months: int) -> int:
    """Calendar-aware month addition on an epoch, clamped to the month's end.

    Subscription periods are commercial months (1/6/12), not fixed day counts:
    a 31 January monthly subscription ends on 28/29 February.
    """
    if months < 0:
        raise ValueError("months must be non-negative")
    value = datetime.fromtimestamp(int(epoch), tz=UTC)
    month_index = value.month - 1 + months
    year = value.year + month_index // 12
    month = month_index % 12 + 1
    day = min(value.day, calendar.monthrange(year, month)[1])
    return int(value.replace(year=year, month=month, day=day).timestamp())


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


def next_period(now: int, period_months: int, paid_until: int | None) -> tuple[int, int]:
    """``(start, end)`` of a newly paid period.

    Paid time is never lost: a renewal (or a different plan bought while one
    is still running) starts when the current paid access ends, not now.
    """
    start = max(int(now), int(paid_until or 0))
    return start, add_months(start, period_months)


def payment_precheck(order: dict | None, transaction_id: str) -> dict | None:
    """Decide early outcomes of applying a payment, or None to proceed.

    The order row is the idempotency anchor: a replay of the transaction that
    already paid it is answered with the existing state, while another
    transaction on a paid order is a conflict and is never silently accepted.
    """
    if order is None:
        return {"outcome": "not_found", "order": None}
    if order["status"] == "paid":
        same = order.get("provider_transaction_id") == transaction_id
        return {"outcome": "replay" if same else "conflict", "order": order}
    if order["status"] != "pending":
        return {"outcome": "not_payable", "order": order}
    return None
