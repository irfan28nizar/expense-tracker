from datetime import date

import pytest

from expense_tracker.models import ValidationError, format_money, month_key, to_cents


@pytest.mark.parametrize(
    "value, expected",
    [(12, 1200), (12.3, 1230), ("12.30", 1230), (0.1 + 0.2, 30), (12.345, 1235), (0.005, 1)],
)
def test_to_cents_rounds_half_up(value, expected):
    assert to_cents(value) == expected


def test_to_cents_rejects_garbage():
    with pytest.raises(ValidationError):
        to_cents("abc")


def test_format_money():
    assert format_money(123456) == "$1,234.56"
    assert format_money(-500, "€") == "-€5.00"


def test_month_key():
    assert month_key(date(2026, 3, 9)) == "2026-03"
