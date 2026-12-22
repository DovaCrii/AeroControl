"""Shared helpers for tabular exports."""

from decimal import Decimal

FORMULA_PREFIXES = ("=", "+", "-", "@")


def neutralize(value):
    """Return a spreadsheet-safe string for an exported cell.

    Excel and LibreOffice execute a cell whose text starts with =, +, - or @,
    so a value copied out of a user-editable field could run on open. Prefixing
    an apostrophe keeps the text visible and inert. AGENTS.md requires this on
    every export.
    """
    if value is None:
        return ""
    if hasattr(value, "strftime"):
        return value.strftime("%Y-%m-%d")
    text = str(value)
    return f"'{text}" if text.startswith(FORMULA_PREFIXES) else text


def display_value(value):
    """El texto con que se **lee** un valor en un PDF, un Word o la pantalla (LV-523).

    No es `neutralize`: un PDF o un párrafo de Word no ejecutan fórmulas, y el
    apóstrofo que `neutralize` antepone a un `-1` o a un `+56...` sale impreso
    (`'+0` en la variación del informe de estado documental). Aquí el texto va tal
    cual, con el formato que se lee en Chile: fecha `DD-MM-AAAA` y coma decimal en
    español (`77,8`). El CSV y el XLSX **no** pasan por acá: ellos siguen con
    `neutralize` y con fechas ISO o tipos reales.
    """
    from django.utils import formats, timezone

    if value is None:
        return ""
    if hasattr(value, "strftime"):
        if hasattr(value, "hour") and timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.strftime("%d-%m-%Y")
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, (float, Decimal)):
        return formats.localize(value, use_l10n=True)
    return str(value)
