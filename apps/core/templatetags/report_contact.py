from django import template
from django.conf import settings

register = template.Library()


def _clean(value):
    return (value or "").strip()


@register.simple_tag
def report_contact():
    """The letterhead contact block, read from settings (see `REPORT_CONTACT_*`).

    Every field is optional (LV-480: there is no default, so nothing made-up is ever
    printed). Besides the four raw fields it returns two ready-to-print lines, each empty
    when it has nothing to say, so a template never has to guess where a separator goes:

    - ``address_line``: the address.
    - ``reach_line``: ``Fono <phone> · <email> · <web>`` with only the fields that exist
      (the word "Fono" only if there is a phone).
    - ``print_line``: ``address · phone · email · web``, the fields that exist, for the print\n      footer.\n    - ``any``: whether there is something to print at all.
    """
    address = _clean(settings.REPORT_CONTACT_ADDRESS)
    web = _clean(settings.REPORT_CONTACT_WEB)
    phone = _clean(settings.REPORT_CONTACT_PHONE)
    email = _clean(settings.REPORT_CONTACT_EMAIL)
    reach = [part for part in (f"Fono {phone}" if phone else "", email, web) if part]
    return {
        "address": address,
        "web": web,
        "phone": phone,
        "email": email,
        "address_line": address,
        "reach_line": " · ".join(reach),
        "print_line": " · ".join(part for part in (address, phone, email, web) if part),
        "any": bool(address or reach),
    }
