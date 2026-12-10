from __future__ import annotations

from datetime import datetime, UTC

import pytest

from audiobook.commercial import PLAN_VERSION, add_months, get_plan, list_plans
from audiobook.errors import ValidationError


def test_official_grid_v1_is_the_validated_one():
    plans = {plan.code: plan for plan in list_plans()}

    assert PLAN_VERSION == "v1"
    assert plans["decouverte"].amount_xof == 0
    assert plans["essentiel"].period_months == 1
    assert plans["essentiel"].amount_xof == 1_500
    assert plans["plus"].period_months == 6
    assert plans["plus"].amount_xof == 8_000
    assert plans["premium"].period_months == 12
    assert plans["premium"].amount_xof == 15_000
    assert all(isinstance(plan.amount_xof, int) for plan in plans.values())
    assert all(plan.currency == "XOF" for plan in plans.values())


def test_six_month_price_is_8000_not_the_rejected_7500():
    assert get_plan("plus").amount_xof == 8_000


def test_only_paid_plans_are_purchasable():
    assert [plan.code for plan in list_plans() if plan.purchasable] == [
        "essentiel",
        "plus",
        "premium",
    ]


def test_unknown_plan_is_a_validation_error():
    with pytest.raises(ValidationError) as excinfo:
        get_plan("plan-inexistant")
    assert excinfo.value.code == "PLAN_UNKNOWN"


def test_add_months_keeps_a_valid_calendar_date():
    assert add_months(datetime(2026, 1, 31, 12, tzinfo=UTC), 1) == datetime(
        2026, 2, 28, 12, tzinfo=UTC
    )
    assert add_months(datetime(2026, 12, 31, tzinfo=UTC), 6) == datetime(
        2027, 6, 30, tzinfo=UTC
    )
    assert add_months(datetime(2026, 3, 15, tzinfo=UTC), 12) == datetime(
        2027, 3, 15, tzinfo=UTC
    )


def test_plan_codes_are_unique_and_amounts_are_positive():
    codes = [plan.code for plan in list_plans()]
    assert len(codes) == len(set(codes))
    for plan in list_plans():
        if plan.code != "decouverte":
            assert plan.amount_xof > 0
            assert plan.period_months > 0
