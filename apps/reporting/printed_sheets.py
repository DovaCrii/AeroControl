"""Lo que se imprime de un informe, sacado de su HTML (apoyo de las pruebas de huellas).

Un informe se muestra dentro de la aplicación, así que su HTML lleva además el menú, la barra
y los botones, que no van al papel y cambian sin que el informe emitido cambie (LV-516). Las
huellas de los informes congelados miran sólo lo impreso:

- las hojas de estilo que carga el documento (deciden cómo sale en papel);
- del `<main>`, todo salvo sus hijos directos que no se imprimen (`NOT_PRINTED`). Lo que
  queda tiene que ser el documento y nada más: algo nuevo que se imprima fuera de las hojas
  falla en vez de quedar sin vigilar.

Fuera de `<main>` no se imprime nada: `app.css` oculta `.navbar`, `.sidebar`, `.skip-link` y
`.modal`, y el resto nace con `hidden` o `d-none`. El sello `.print-stamp` lo apaga
`report-a4.css`, por eso se exige que el documento la cargue.
"""

import hashlib
from html.parser import HTMLParser

#: Clases que `@media print` oculta (`app.css`; `.no-print` y `.print-stamp`, `report-a4.css`).
NOT_PRINTED = {"d-print-none", "no-print", "print-stamp"}
#: El documento: el contenedor de las hojas A4, o la hoja única del Dato Ejecutivo.
DOCUMENT = {"rpt-doc", "rpt-sheet"}
SHEET = {"rpt-page", "rpt-sheet"}
VOID = frozenset(
    "area base br col embed hr img input link meta source track wbr".split()
)


class _Reader(HTMLParser):
    def __init__(self, html):
        super().__init__(convert_charrefs=False)
        self.starts = [0]
        for line in html.splitlines(keepends=True):
            self.starts.append(self.starts[-1] + len(line))
        self.html = html
        self.stylesheets = []
        self.children = []  # hijos directos de <main>: (clases, inicio, fin)
        self.sheets = 0
        self.mains = 0
        self.depth = None  # profundidad dentro de <main>; None = fuera
        self.open = None
        self.feed(html)
        self.close()

    def _offset(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        if tag == "link" and attrs.get("rel") == "stylesheet":
            self.stylesheets.append(self.get_starttag_text())
        if tag == "main":
            self.mains += 1
            self.depth = 0
            return
        if self.depth is None:
            return
        if self.depth == 0:
            self.open = (classes, self._offset())
        if classes & SHEET and not (self.open[0] & NOT_PRINTED):
            self.sheets += 1
        if tag in VOID:
            if self.depth == 0:
                self._end_child(self._offset() + len(self.get_starttag_text()))
        else:
            self.depth += 1

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID and self.depth is not None:
            self.handle_endtag(tag)  # `<path />` dentro de un SVG

    def handle_endtag(self, tag):
        if self.depth is None or tag in VOID:
            return
        if tag == "main":
            assert self.depth == 0, (
                f"etiquetas sin cerrar dentro de <main>: {self.depth}"
            )
            self.depth = None
            return
        self.depth -= 1
        if self.depth == 0:
            self._end_child(self.html.index(">", self._offset()) + 1)

    def _end_child(self, end):
        classes, start = self.open
        self.children.append((classes, start, end))

    def handle_data(self, data):
        assert not (self.depth == 0 and data.strip()), (
            f"texto suelto en <main>, que se imprimiría: {data.strip()[:60]!r}"
        )


def printed(html):
    """`(hojas, texto impreso)`. Falla si no encuentra hojas o si se imprime algo más."""
    # `<now>` es la marca con que el snapshot reemplaza la hora del sello: no es una etiqueta.
    html = html.replace("\r\n", "\n").replace("<now>", "[now]")
    read = _Reader(html)
    assert read.mains == 1, f"se esperaba un <main>, hay {read.mains}"
    assert any("css/report-a4.css" in link for link in read.stylesheets), (
        "sin report-a4.css el sello de impresión y los botones saldrían en papel"
    )
    documents = []
    for classes, start, end in read.children:
        if classes & NOT_PRINTED:
            continue
        assert classes & DOCUMENT, (
            f"se imprime algo fuera de las hojas: {html[start : start + 80]!r}"
        )
        documents.append(html[start:end])
    assert documents and read.sheets, "no se encontró ninguna hoja que imprimir"
    return read.sheets, "\n".join([*read.stylesheets, *documents]) + "\n"


def fingerprint(html):
    """`(hojas, huella)` de lo impreso."""
    sheets, text = printed(html)
    return sheets, hashlib.sha256(text.encode()).hexdigest()[:16]
