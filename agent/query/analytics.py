"""Deterministic decimal arithmetic helpers for query results."""

from decimal import Decimal
from ..core import Problem


def decimal_number(value):
    number = Decimal(str(value))
    if not number.is_finite():
        raise Problem("Google returned a non-finite number.")
    return number


def percent_change(current, previous):
    current = decimal_number(current)
    previous = decimal_number(previous)
    if previous == 0:
        return None
    return (current - previous) / previous * Decimal("100")
