"""Short formatters shared by the CLI and the page."""

from __future__ import annotations


def gb(nbytes: float) -> str:
    """Decimal gigabytes, two places."""
    return f"{nbytes / 1e9:.2f} GB"


def money(usd: float) -> str:
    """Dollars. Whole dollars from $100 up, otherwise cents."""
    sign = "-" if usd < 0 else ""
    amount = abs(usd)
    if amount >= 100:
        return f"{sign}${round(amount):,.0f}"
    return f"{sign}${amount:,.2f}"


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
