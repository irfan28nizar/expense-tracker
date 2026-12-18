"""Domain models and money helpers."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Union

Number = Union[int, float, str, Decimal]


class ValidationError(ValueError):
    """Raised when user input fails validation."""


def to_cents(amount: Number) -> int:
    """Convert a user-entered amount (e.g. 12.345, "12.30") to integer cents."""
    try:
        value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError):
        raise ValidationError(f"Invalid amount: {amount!r}") from None
    return int(value * 100)


def from_cents(cents: int) -> float:
    return cents / 100


def format_money(cents: int, symbol: str = "$") -> str:
    sign = "-" if cents < 0 else ""
    return f"{sign}{symbol}{abs(cents) / 100:,.2f}"


def month_key(d: date) -> str:
    """Return the YYYY-MM key used for monthly grouping and budgets."""
    return d.strftime("%Y-%m")


@dataclass(frozen=True)
class Category:
    id: int
    name: str
    color: str


@dataclass(frozen=True)
class Expense:
    id: int
    amount_cents: int
    category_id: int
    category_name: str
    spent_on: date
    description: str

    @property
    def amount(self) -> float:
        return from_cents(self.amount_cents)


@dataclass(frozen=True)
class Budget:
    id: int
    category_id: int
    category_name: str
    month: str
    amount_cents: int
