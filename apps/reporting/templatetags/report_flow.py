"""LV-525: una sección de una hoja del diseño 4.

Cada plantilla de sección del diseño 3 dibuja una hoja entera (encabezado, cuerpo y pie). El
diseño 4 pone varias en la misma hoja, así que aquí se dibuja la plantilla tal cual y se toma
su cuerpo y su nota de fuente. Así no hay una segunda copia del dibujo de cada sección, y las
plantillas del 3 —las de los informes congelados— no se tocan.
"""

from django import template
from django.utils.safestring import mark_safe

register = template.Library()

BODY = '<div class="rpt-body rpt2-body">'
FOOT = '<div class="rpt-foot'
NOTE = '<div class="rpt-foot-note">'
IDENT = '<div class="rpt-foot-id">'


def split_sheet(html):
    """`(cuerpo, nota de fuente)` del HTML de una hoja de sección."""
    start = html.index(BODY) + len(BODY)
    foot = html.rindex(FOOT, 0, html.rindex(NOTE))
    body = html[start:foot].rstrip().removesuffix("</div>")
    note = html[html.rindex(NOTE) + len(NOTE) : html.rindex(IDENT)]
    return body, note.strip().removesuffix("</div>").strip()


@register.simple_tag(takes_context=True)
def flow_segment(context, segment):
    """La sección `segment` (`{template, sheet}`), sin encabezado ni pie de hoja."""
    sheet = segment["sheet"]
    engine = context.template.engine
    with context.push(sheet=sheet, page=sheet["page"], pages=context["total_pages"]):
        html = engine.get_template(segment["template"]).render(context)
    body, note = split_sheet(html)
    # HTML que ya salió de una plantilla con autoescape: no entra texto sin escapar.
    return mark_safe(  # nosec B308 B703
        f'<div class="rpt4-seg">{body}<div class="rpt4-note">{note}</div></div>'
    )
