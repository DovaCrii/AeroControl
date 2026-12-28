"""Annual correlative folios (`PREFIX-<year>-<seq>`)."""

import re

from django.db.models import IntegerField
from django.db.models.functions import Cast, Substr


def next_folio(queryset, field, prefix):
    """The folio after the highest sequence number already used.

    LV-610: the sequence is compared as a number. Ordered as text, "999" sorts
    after "1000", so the folio after 1000 was computed as 1000 again and every
    later save hit the unique constraint. Folios with a non-numeric tail are not
    part of the correlative and are ignored.
    """
    last = (
        queryset.select_for_update()
        .filter(**{f"{field}__regex": rf"^{re.escape(prefix)}[0-9]+$"})
        .order_by(Cast(Substr(field, len(prefix) + 1), IntegerField()).desc())
        .values_list(field, flat=True)
        .first()
    )
    next_seq = int(last[len(prefix) :]) + 1 if last else 1
    return f"{prefix}{next_seq:03d}"
