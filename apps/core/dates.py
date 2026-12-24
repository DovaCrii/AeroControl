"""Parsing of dates that arrive from the query string or a form post."""

from datetime import date

#: Outside these bounds a value is a typo or a probe, and the date arithmetic that
#: follows it (adding days, stepping a month, the previous period of equal length)
#: overflows into a 500.
MIN_DATE = date(1900, 1, 1)
MAX_DATE = date(2999, 12, 31)


def parse_safe_date(value):
    """`YYYY-MM-DD` as a date, or `None` when malformed or out of range."""
    try:
        parsed = date.fromisoformat(value or "")
    except (TypeError, ValueError):
        return None
    return parsed if MIN_DATE <= parsed <= MAX_DATE else None


def parse_safe_month(value):
    """`YYYY-MM` as the first day of that month, or `None`."""
    return parse_safe_date(f"{value}-01") if value and len(value) == 7 else None
