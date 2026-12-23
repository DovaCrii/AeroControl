"""Lo que se imprime de un informe, sacado de su HTML (apoyo de las pruebas de huellas).

Un informe se muestra dentro de la aplicación, así que su HTML lleva además el menú, la barra
y los botones, que no van al papel y cambian sin que el informe emitido cambie (LV-516). Las
huellas de los informes congelados miran sólo lo impreso:

- las hojas de estilo que carga el documento y sus `<style>`, estén donde estén (deciden cómo
  sale en papel). Un `<link media="screen">` queda fuera: el navegador no lo aplica al imprimir
  (LV-528, la hoja del panel «Estado del informe»);
- los atributos de `<html>`, `<body>`, `<main>` y lo que envuelva a `<main>` (un `style` o una
  clase ahí cambia todo lo que se imprime);
- del `<main>`, todo salvo sus hijos directos que no se imprimen. Lo que queda tiene que ser el
  documento y nada más: algo nuevo que se imprima fuera de las hojas falla en vez de quedar sin
  vigilar.

Fuera de `<main>` no puede imprimirse nada: lo que haya ahí tiene que estar oculto en papel o
la huella falla. Lo que se oculta sale de las reglas `@media print` de `app.css` y
`report-a4.css` (por eso se exige que el documento cargue las dos), más `hidden` y `d-none` de
Bootstrap.
"""

import hashlib
import re
from html.parser import HTMLParser
from pathlib import Path

PRINT_SHEETS = ("css/app.css", "css/report-a4.css")


def _hidden_on_paper():
    """Las clases que un `@media print` de `PRINT_SHEETS` deja en `display: none`."""
    hidden = set()
    for name in PRINT_SHEETS:
        path = Path(__file__).resolve().parents[2] / "static" / name
        css = re.sub(r"/\*.*?\*/", "", path.read_text("utf-8"), flags=re.S)
        for block in re.findall(r"@media print\s*\{((?:[^{}]*\{[^{}]*\})*)", css):
            for selectors, body in re.findall(r"([^{}]+)\{([^{}]*)\}", block):
                if re.search(r"display:\s*none", body):
                    for selector in selectors.split(","):
                        found = re.fullmatch(
                            r"(?:html body )?\.([\w-]+)", selector.strip()
                        )
                        if found:
                            hidden.add(found[1])
    return frozenset(hidden)


NOT_PRINTED = _hidden_on_paper()
#: Etiquetas que el navegador nunca dibuja.
NOT_DRAWN = frozenset({"head", "script", "style", "template"})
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
        self.styles = []  # contenido de cada <style>, con su etiqueta de apertura
        self.in_style = False
        self.outside = []  # abiertos fuera de <main>: [etiqueta, apertura, oculto, tiene_main]
        self.wrappers = []  # aperturas de <main> y de todo lo que lo envuelve
        self.children = []  # hijos directos de <main>: (clases, inicio, fin)
        self.sheets = 0
        self.mains = 0
        self.depth = None  # profundidad dentro de <main>; None = fuera
        self.open = None
        self.feed(html)
        self.close()
        while self.outside:
            self._close_outside()

    def _offset(self):
        line, column = self.getpos()
        return self.starts[line - 1] + column

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        classes = set((attrs.get("class") or "").split())
        screen_only = attrs.get("media") == "screen"
        if tag == "link" and attrs.get("rel") == "stylesheet" and not screen_only:
            self.stylesheets.append(self.get_starttag_text())
        if tag == "style":
            self.in_style = True
            self.styles.append(self.get_starttag_text())
        if self.depth is None:
            self._open_outside(tag, attrs, classes)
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

    def _open_outside(self, tag, attrs, classes):
        hidden = bool(
            (self.outside and self.outside[-1][2])
            or tag in NOT_DRAWN
            or classes & NOT_PRINTED
            or "hidden" in attrs
            or (
                "d-none" in classes
                and not any(
                    c.startswith("d-print-") and c != "d-print-none" for c in classes
                )
            )
        )
        if tag == "main":
            self.mains += 1
            assert not hidden and not (classes & NOT_PRINTED), "<main> no se imprime"
            for entry in self.outside:
                entry[3] = True
            self.wrappers = [entry[1] for entry in self.outside]
            self.wrappers.append(self.get_starttag_text())
            self.depth = 0
            return
        if tag in VOID:
            assert hidden or tag in {"meta", "link", "base"}, (
                f"se imprime algo fuera de <main>: {self.get_starttag_text()[:80]!r}"
            )
            return
        self.outside.append([tag, self.get_starttag_text(), hidden, False])

    def _close_outside(self):
        tag, start, hidden, holds_main = self.outside.pop()
        assert hidden or holds_main or tag in {"html", "body"}, (
            f"se imprime algo fuera de <main>: {start[:80]!r}"
        )

    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID:
            self.handle_endtag(tag)  # `<path />` dentro de un SVG

    def handle_endtag(self, tag):
        if tag == "style":
            self.in_style = False
        if tag in VOID:
            return
        if self.depth is None:
            if any(entry[0] == tag for entry in self.outside):
                while self.outside[-1][0] != tag:
                    self._close_outside()
                self._close_outside()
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
        if self.in_style:
            self.styles.append(data)
        elif self.depth is None and data.strip() and self.outside:
            tag, _, hidden, _ = self.outside[-1]
            assert hidden or tag == "html", (
                f"texto suelto fuera de <main>, que se imprimiría: {data.strip()[:60]!r}"
            )
        assert not (self.depth == 0 and data.strip()), (
            f"texto suelto en <main>, que se imprimiría: {data.strip()[:60]!r}"
        )


def printed(html):
    """`(hojas, texto impreso)`. Falla si no encuentra hojas o si se imprime algo más."""
    # `<now>` es la marca con que el snapshot reemplaza la hora del sello: no es una etiqueta.
    html = html.replace("\r\n", "\n").replace("<now>", "[now]")
    read = _Reader(html)
    assert read.mains == 1, f"se esperaba un <main>, hay {read.mains}"
    for name in PRINT_SHEETS:
        assert any(name in link for link in read.stylesheets), (
            f"sin {name} lo que sólo es de pantalla saldría en papel"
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
    parts = [*read.wrappers, *read.stylesheets, *read.styles, *documents]
    return read.sheets, "\n".join(parts) + "\n"


def fingerprint(html):
    """`(hojas, huella)` de lo impreso."""
    sheets, text = printed(html)
    return sheets, hashlib.sha256(text.encode()).hexdigest()[:16]
