"""LV-355 F1: la tubería de exportación de los informes operativos.

Un informe entrega `headers + rows` **una sola vez** y de ahí salen el CSV, el XLSX
y el DOCX. Antes había cuatro escritores XLSX (`compliance/report_views.py` dos,
`registry/report_views.py`, `workboard/views.py`), cuatro CSV con BOM escritos a
mano y el bucle de autoancho copiado en cada uno; el nombre del archivo lo
decidía cada vista (`aerocontrol-cumplimiento.pdf`, sin fecha).

**Qué NO hace**: no toca el informe mensual a la DGAC (su A4 es un contrato
congelado) ni los listados de `CsvExportMixin`, que exportan modelos y no
informes. El PDF sigue en `apps.core.pdf` (la tubería PDF es F2).

⚠️ **La neutralización de fórmulas es obligatoria y no se reimplementa**: todo
valor de texto que entra a un CSV o a un XLSX pasa por `apps.core.exports.
neutralize`, la misma función que usa `CsvExportMixin`. Excel y LibreOffice
ejecutan una celda que empieza con `=`, `+`, `-` o `@`, y el valor viene de campos
que alguien escribió. Se aplica **aquí, al escribir**, y no en cada vista: una
vista nueva que olvide neutralizar sigue siendo inerte. El DOCX no la necesita
(un párrafo de Word no ejecuta nada) y por eso escribe el texto tal cual.

**LV-523 (R6)**: neutralizar es cosa de **texto**. Un número o una fecha que llega
como tal (`int`, `float`, `Decimal`, `date`) se escribe en el XLSX como número o
fecha de verdad, con su formato (`dd-mm-yyyy`, entero, decimal) y alineado a la
derecha: antes `neutralize` lo volvía texto y no se podía sumar ni ordenar. Un
**texto** que parece número (`-1`, `+56912345678`) sigue siendo texto y sigue
neutralizado: la protección depende del tipo que entrega el informe, no de cómo se
ve el valor.
"""

import csv
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from io import BytesIO, StringIO

from django.http import HttpResponse
from django.utils import timezone
from django.utils.translation import gettext as _

from apps.core.exports import display_value, neutralize

CSV_TYPE = "text/csv; charset=utf-8"
XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"

# El ancho de columna que ninguna celda larga ensancha más allá: una descripción
# de 200 caracteres no tiene que hacer una hoja que no cabe en pantalla.
MAX_COLUMN_WIDTH = 40
DOCX_SIDE_MARGIN_IN = 0.6
BOM = "﻿"  # escrita como escape: un BOM literal en el fuente es invisible

# LV-523 (R6): los formatos de celda del XLSX para lo que no es texto.
XLSX_DATE_FORMAT = "dd-mm-yyyy"
XLSX_INTEGER_FORMAT = "0"
XLSX_DECIMAL_FORMAT = "0.0#"
# El «sin dato» de un informe (un guion): en una columna de fechas o de números
# no la vuelve columna de texto.
PLACEHOLDERS = frozenset({"", "—", "-"})


def dated_filename(stem, as_of, extension):
    """`stem_AAAA-MM-DD.ext`: **el nombre de todo informe operativo** (S12).

    La fecha es la del corte del informe (`as_of`), no la de la descarga: dos
    archivos bajados en días distintos del mismo corte se reconocen como el mismo
    informe, y uno que se archiva en una carpeta dice de cuándo es. El informe
    mensual a la DGAC **no** pasa por aquí: su nombre es el código del documento.
    """
    return f"{stem}_{as_of:%Y-%m-%d}.{extension}"


def download(content, content_type, filename):
    """Una respuesta de descarga con el nombre ya decidido."""
    response = HttpResponse(content, content_type=content_type)
    response["Content-Disposition"] = f'attachment; filename="{filename}"'
    return response


@dataclass(frozen=True)
class Table:
    """Una tabla de informe: lo único que un informe entrega a la tubería.

    - `headers` y `rows`: la tabla. Los valores pueden ser cualquier cosa que
      `neutralize` entienda (texto, número, fecha, `None`).
    - `sheet`: el nombre de la hoja del XLSX.
    - `heading`: el título sobre la tabla en el CSV y el DOCX (el XLSX usa `sheet`).
    - `footer`: una fila de totales; va en negrita y dentro del filtro del XLSX.
    """

    headers: tuple
    rows: tuple
    sheet: str = ""
    heading: str = ""
    footer: tuple | None = None


def _typed(value):
    """`(valor, formato)` de una celda de XLSX; el formato es `None` para el texto.

    El **texto** pasa siempre por `neutralize` (`str` que empieza con `=`, `+`, `-`
    o `@` queda inerte). Sólo lo que llega ya como número o fecha se escribe como
    tal: un `-5` de verdad es un número, y un `"-5"` que alguien tecleó es texto.
    """
    if isinstance(value, bool) or value is None:
        return neutralize(value), None
    if isinstance(value, datetime):
        if timezone.is_aware(value):
            value = timezone.localtime(value)
        return value.date(), XLSX_DATE_FORMAT
    if isinstance(value, date):
        return value, XLSX_DATE_FORMAT
    if isinstance(value, int):
        return value, XLSX_INTEGER_FORMAT
    if isinstance(value, (float, Decimal)):
        return float(value), XLSX_DECIMAL_FORMAT
    return neutralize(value), None


def _footer_value(value):
    """Los números de una fila de totales se escriben como números."""
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return value
    return neutralize(value)


def _is_numeric_column(rows, column):
    """¿La columna es de números o fechas? (sus celdas y su encabezado van a la derecha)

    Basta que lo sea todo lo que tiene dato; un guion o una celda vacía no la
    vuelve de texto.
    """
    seen = False
    for row in rows:
        if column >= len(row):
            continue
        value = row[column]
        if isinstance(value, str) and value in PLACEHOLDERS or value is None:
            continue
        if _typed(value)[1] is None:
            return False
        seen = True
    return seen


def _shown_length(value):
    """Cuántos caracteres ocupa una celda al abrirla (para el ancho de columna)."""
    if isinstance(value, (datetime, date)):
        return 10
    return len(str(value if value is not None else ""))


def to_csv(tables, preamble=(), trailing_blank=False):
    """CSV con BOM (para que Excel detecte UTF-8) y fin de línea `\\r\\n`.

    `preamble`: filas sueltas antes de las tablas (título, fecha de corte). Entre
    una tabla y la siguiente va una fila en blanco; `trailing_blank` agrega una
    también al final (el catastro la tenía).
    """
    buffer = StringIO()
    writer = csv.writer(buffer, lineterminator="\r\n")
    for row in preamble:
        writer.writerow([neutralize(value) for value in row])
    if preamble:
        writer.writerow([])
    for index, table in enumerate(tables):
        if index:
            writer.writerow([])
        if table.heading:
            writer.writerow([neutralize(table.heading)])
        writer.writerow([neutralize(head) for head in table.headers])
        for row in table.rows:
            writer.writerow([neutralize(value) for value in row])
        if table.footer is not None:
            writer.writerow([_footer_value(value) for value in table.footer])
    if trailing_blank:
        writer.writerow([])
    return (BOM + buffer.getvalue()).encode("utf-8")


def to_xlsx(tables, preamble=()):
    """XLSX: una hoja por tabla, encabezado en negrita, panel y filtro anclados
    **en la fila de encabezados** y ancho de columna por contenido.

    `preamble`: frases sueltas arriba de cada hoja (el corte del catastro), con
    una fila en blanco de separación. El filtro se ancla en el encabezado y no en
    `sheet.dimensions`: con un preámbulo, `dimensions` tomaría una frase por
    título de columna.

    Se escribe por coordenada y no con `append`: un `append([])` avanza el cursor
    interno de openpyxl sin crear celda, y la negrita y el filtro quedaban un
    renglón corridos.
    """
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font
    from openpyxl.utils import get_column_letter

    right = Alignment(horizontal="right")
    workbook = Workbook()
    for index, table in enumerate(tables):
        sheet = workbook.active if index == 0 else workbook.create_sheet()
        sheet.title = table.sheet or table.heading or "Hoja"
        numeric = {
            column
            for column in range(len(table.headers))
            if _is_numeric_column(table.rows, column)
        }

        for offset, sentence in enumerate(preamble, start=1):
            sheet.cell(row=offset, column=1, value=neutralize(sentence))
        header_row = len(preamble) + 2 if preamble else 1
        for column, head in enumerate(table.headers, start=1):
            cell = sheet.cell(row=header_row, column=column, value=neutralize(head))
            cell.font = Font(bold=True)
            if column - 1 in numeric:
                cell.alignment = right
        row_number = header_row
        for row_number, row in enumerate(table.rows, start=header_row + 1):
            for column, value in enumerate(row, start=1):
                typed, number_format = _typed(value)
                cell = sheet.cell(row=row_number, column=column, value=typed)
                if number_format:
                    cell.number_format = number_format
                    cell.alignment = right
                elif column - 1 in numeric:
                    cell.alignment = (
                        right  # el guion de «sin dato» queda con sus números
                    )
        if table.footer is not None:
            row_number += 1
            for column, value in enumerate(table.footer, start=1):
                cell = sheet.cell(
                    row=row_number, column=column, value=_footer_value(value)
                )
                cell.font = Font(bold=True)
                if isinstance(cell.value, (int, float)):
                    cell.number_format = (
                        XLSX_DECIMAL_FORMAT
                        if isinstance(cell.value, float)
                        else XLSX_INTEGER_FORMAT
                    )
                    cell.alignment = right

        sheet.freeze_panes = f"A{header_row + 1}"
        sheet.auto_filter.ref = (
            f"A{header_row}:{get_column_letter(len(table.headers))}{row_number}"
        )
        for column in sheet.columns:
            sheet.column_dimensions[column[0].column_letter].width = min(
                max(_shown_length(cell.value) for cell in column) + 2,
                MAX_COLUMN_WIDTH,
            )

    output = BytesIO()
    workbook.save(output)
    return output.getvalue()


def _field(paragraph, instruction):
    """Un campo de Word (`PAGE`, `NUMPAGES`) dentro de un párrafo.

    Se escribe como campo simple y no como texto: Word lo recalcula al abrir y al
    imprimir, así que «Página 2 de 3» es la real y no un número fijo.
    """
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    run = paragraph.add_run()
    begin = OxmlElement("w:fldChar")
    begin.set(qn("w:fldCharType"), "begin")
    code = OxmlElement("w:instrText")
    code.set(qn("xml:space"), "preserve")
    code.text = f" {instruction} "
    separate = OxmlElement("w:fldChar")
    separate.set(qn("w:fldCharType"), "separate")
    placeholder = OxmlElement("w:t")
    placeholder.text = "1"
    end = OxmlElement("w:fldChar")
    end.set(qn("w:fldCharType"), "end")
    for part in (begin, code, separate, placeholder, end):
        run._r.append(part)
    return run


def _docx_letterhead(document, as_of, reference):
    """Membrete y pie del Word (LV-523, R8): el logo de la J.E.J., la referencia y el
    corte arriba; la línea legal y «Página X de Y» abajo. Es el mismo membrete que
    lleva el PDF (`apps.core.pdf`), con los mismos textos (`branding`)."""
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_TAB_ALIGNMENT
    from docx.shared import Inches, Pt, RGBColor

    from apps.core import branding

    stamp = as_of or timezone.localdate()
    cut = _("Generated: %(date)s") % {"date": display_value(stamp)}
    section = document.sections[0]
    usable = section.page_width - section.left_margin - section.right_margin

    header = section.header
    header.is_linked_to_previous = False
    paragraph = header.paragraphs[0]
    paragraph.paragraph_format.tab_stops.add_tab_stop(usable, WD_TAB_ALIGNMENT.RIGHT)
    logo = branding.logo_path()
    if logo is not None:
        paragraph.add_run().add_picture(str(logo), width=Inches(1.4))
    else:
        run = paragraph.add_run(branding.LEGAL_NAME)
        run.bold = True
    run = paragraph.add_run("\t" + (f"{reference}\n" if reference else "") + cut)
    run.font.size = Pt(8)
    run.font.color.rgb = RGBColor(0x38, 0x42, 0x52)

    footer = section.footer
    footer.is_linked_to_previous = False
    paragraph = footer.paragraphs[0]
    paragraph.paragraph_format.tab_stops.add_tab_stop(usable, WD_TAB_ALIGNMENT.RIGHT)
    paragraph.alignment = WD_ALIGN_PARAGRAPH.LEFT
    # «Página X de Y» con la misma cadena traducida que el PDF; los dos números son
    # campos de Word, que escribe el programa y no este código.
    before, rest = _("Page %(page)s of %(total)s").split("%(page)s")
    between, after = rest.split("%(total)s")
    runs = [paragraph.add_run(branding.FOOTER_LINE + "\t" + before)]
    runs.append(_field(paragraph, "PAGE"))
    runs.append(paragraph.add_run(between))
    runs.append(_field(paragraph, "NUMPAGES"))
    runs.append(paragraph.add_run(after))
    for run in runs:
        run.font.size = Pt(8)


def to_docx(title, blocks, as_of=None, reference=""):
    """DOCX con la plantilla controlada: membrete, título, y luego los bloques en orden.

    Cada bloque es `("paragraph", texto)`, `("heading", texto)` o
    `("table", Table)`. Las tablas llevan el estilo de la plantilla y los
    márgenes laterales son los de siempre (0,6 pulgadas): cuatro columnas más no
    caben en los 1,25 por defecto de Word.

    LV-523 (R8): el documento lleva **membrete** (logo, referencia y fecha de corte
    `as_of`, que por omisión es hoy) y **pie con «Página X de Y»**, y las celdas se
    escriben con `display_value` (fecha `DD-MM-AAAA`, coma decimal), con los números
    y las fechas a la derecha.
    """
    from docx import Document
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.shared import Inches

    document = Document()
    for section in document.sections:
        section.left_margin = Inches(DOCX_SIDE_MARGIN_IN)
        section.right_margin = Inches(DOCX_SIDE_MARGIN_IN)
    _docx_letterhead(document, as_of, reference)
    document.add_heading(title, 0)
    for kind, payload in blocks:
        if kind == "paragraph":
            document.add_paragraph(payload)
        elif kind == "heading":
            document.add_heading(payload, level=1)
        elif kind == "table":
            grid = document.add_table(rows=1, cols=len(payload.headers))
            grid.style = "Light Shading Accent 1"
            numeric = {
                column
                for column in range(len(payload.headers))
                if _is_numeric_column(payload.rows, column)
            }
            for column, (cell, header) in enumerate(
                zip(grid.rows[0].cells, payload.headers)
            ):
                cell.text = str(header)
                if column in numeric:
                    cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
            for row in payload.rows:
                for column, (cell, value) in enumerate(zip(grid.add_row().cells, row)):
                    cell.text = display_value(value)
                    if column in numeric:
                        cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.RIGHT
        else:  # pragma: no cover - un bloque mal escrito es un error del informe
            raise ValueError(f"bloque desconocido: {kind!r}")
    output = BytesIO()
    document.save(output)
    return output.getvalue()


def cost_center_filter(params, user=None):
    """La faena pedida en `?cost_center=` o `None` (S6).

    Antes estaba escrita dos veces, en `compliance/report_views.py` y en
    `registry/report_views.py`. Un valor que no es un UUID, o de una faena
    archivada, es **«sin filtro»** y no un 500 ni «no hay nada»: llega de un
    marcador viejo o de un enlace pegado a mano.

    Con `user`, sólo cuentan las faenas de las empresas que esa persona ve
    (LV-372, F-08): la de otra empresa es «sin filtro», no una ventana a lo que hay
    detrás. Sin consultas propias (subconsulta en el `WHERE`).
    """
    from apps.core.views import lookup_by_pk
    from apps.core.tenancy import scope_queryset_to_visible_tenants
    from apps.registry.models import CostCenter

    raw = params.get("cost_center")
    if not raw:
        return None
    queryset = CostCenter.objects.filter(is_active=True)
    if user is not None:
        queryset = scope_queryset_to_visible_tenants(queryset, user)
    return lookup_by_pk(queryset, raw)
