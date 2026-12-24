"""Short formatters shared by the CLI and the page."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal


def gb(nbytes: float, *, places: int = 2) -> str:
    """Decimal gigabytes, with thousands separators.

    ``places`` is 2 in the working numbers and 0 in the hero. Half-up
    rounding matches on Python 3.11, 3.12, and 3.13.
    """
    quantum = Decimal("1") if places <= 0 else Decimal(f"1e-{places}")
    number = Decimal(f"{abs(nbytes) / 1e9:.8f}").quantize(quantum, rounding=ROUND_HALF_UP)
    sign = "-" if nbytes < 0 else ""
    if places <= 0:
        return f"{sign}{int(number):,} GB"
    return f"{sign}{number:,.{places}f} GB"


def _cents(amount: float) -> Decimal:
    """Nearest cent, half up.

    ``round`` is banker's rounding, and a sum that lands on ``x.5`` can be a
    hair under or over that boundary on another CPython. Formatting to a fixed
    number of places first makes $857.50 stay $858 on 3.11, 3.12, and 3.13.
    """
    return Decimal(f"{amount:.6f}").quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def cents(amount: float) -> int:
    """Price in integer cents, half up, stable across CPython versions."""
    return int(_cents(amount) * 100)


def money(usd: float) -> str:
    """Dollars. Whole dollars from $100 up, otherwise cents."""
    sign = "-" if usd < 0 else ""
    cents = _cents(abs(usd))
    if cents >= 100:
        whole = int(cents.quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        return f"{sign}${whole:,}"
    return f"{sign}${cents:,.2f}"


def hours(seconds: float) -> str:
    """Hours, one decimal."""
    return f"{seconds / 3600:.1f} h"


def minutes_label(seconds: float) -> str:
    """Minutes, rounded when the value is within 0.05 of an integer."""
    minutes = seconds / 60.0
    if abs(minutes - round(minutes)) < 0.05:
        whole = round(minutes)
        unit = "minute" if whole == 1 else "minutes"
        return f"{whole} {unit}"
    return f"{minutes:.1f} min"


def percent(fraction: float) -> str:
    """A fraction as a whole percent."""
    return f"{round(fraction * 100):.0f}%"
