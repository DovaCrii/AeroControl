"""LV-620: leer la Resolución Exenta de la JAC que aprueba el seguro RPA.

Mismo criterio que los otros lectores del repo (`core.pdf_text`,
`maintenance.intake_readers`): **propone, nunca escribe**, ante la duda deja el
campo en `None` y nunca levanta. La persona revisa y confirma.

El cuerpo de la resolución no trae fecha: se usa la de la firma digital
(«Fecha: AAAA.MM.DD» en la apariencia de la firma, o la de la firma misma) y quien
la muestra la marca como tal.
"""

import io
import logging
import re
from dataclasses import dataclass
from datetime import date

from apps.core.pdf_text import text_from_pdf

logger = logging.getLogger(__name__)

PAGES_TO_READ = 4

MONTHS = {
    "enero": 1,
    "febrero": 2,
    "marzo": 3,
    "abril": 4,
    "mayo": 5,
    "junio": 6,
    "julio": 7,
    "agosto": 8,
    "septiembre": 9,
    "setiembre": 9,
    "octubre": 10,
    "noviembre": 11,
    "diciembre": 12,
}

NUMBER_SIGN = r"N\s*[º°o]?\s*"
RECOGNIZED = re.compile(
    r"APRUEBA\s+SEGUROS?\s+RPA|APRU[EÉ]BASE\s+el\s+seguro", re.IGNORECASE
)
# Sólo en mayúsculas: el encabezado. Los «Vistos» citan otras resoluciones en
# minúsculas («la Resolución Exenta N° 604»).
HEADING = re.compile(rf"RESOLUCI[OÓ]N\s+EXENTA\s+{NUMBER_SIGN}(\d[\d.]*\d|\d)")
CERTIFICATE = re.compile(rf"Certificado\s+{NUMBER_SIGN}([\w./-]*\w)", re.IGNORECASE)
POLICY = re.compile(
    rf"p[oó]liza(?:\s+de\s+seguros?)?\s+{NUMBER_SIGN}([\w./-]*\w)", re.IGNORECASE
)
INSURER = re.compile(
    rf"p[oó]liza(?:\s+de\s+seguros?)?\s+{NUMBER_SIGN}[\w./-]*\w\s+de\s+"
    r"(.+?)(?=\s*,|\s*;|\s+en\s+los\s+siguientes|\s+que\s|$)",
    re.IGNORECASE,
)

# Las etiquetas del bloque de términos, en mayúsculas como las escribe la JAC.
LABELS = {
    "operator": r"OPERADOR",
    "registry": r"REGISTRO\s+D\.?\s*G\.?\s*A\.?\s*C\.?",
    "third_party": r"SEGURO\s+POR\s+DA[ÑN]OS\s+A\s+TERCEROS",
    "activity": r"ACTIVIDAD",
    "zones": r"ZONAS?\s+AUTORIZADAS?\s+DE\s+VUELO",
    # El papel no suele traerlos; si vienen, se cotejan con la aeronave.
    "serial": r"(?:N[UÚ]MERO|N[º°])\s+DE\s+SERIE",
    "registration": r"MATR[IÍ]CULA",
    "valid_from": r"INICIO\s+DE\s+VIGENCIA",
    "valid_until": r"T[EÉ]RMINO\s+DE\s+VIGENCIA",
}
LABEL_AT = re.compile(
    "|".join(rf"(?P<{key}>{pattern})\s*:" for key, pattern in LABELS.items())
)
REGISTRY_NUMBER = r"\d[\d.]*\d|\d"
# «N° 1.234, 1.235 y RPA-1236»: los que siguen al primero en la misma línea.
MORE_REGISTRIES = re.compile(
    rf"\s*(?:,|/|;|\by\b|\be\b)\s*(?:RPA[\s-]*|{NUMBER_SIGN})?({REGISTRY_NUMBER})"
)
# Donde termina el último valor del bloque.
BLOCK_END = re.compile(r"\sSer[aá]\s+de\s+responsabilidad|\s2\.\s")

SPANISH_DATE = re.compile(
    r"(\d{1,2})\s*(?:de\s+)?([A-Za-zé]+)\s+(?:de|del)\s+(\d{4})", re.IGNORECASE
)
SIGNATURE_DATE = re.compile(r"Fecha\s*:\s*(\d{4})[.\-/](\d{2})[.\-/](\d{2})")

# Los campos que se anuncian como «no se leyó», en el orden del formulario.
READ_FIELDS = (
    "resolution_number",
    "signed_date",
    "valid_from",
    "valid_until",
    "certificate_number",
    "policy_number",
    "insurer",
    "dgac_registry",
    "activity",
    "authorized_zones",
    "third_party_cover",
)


@dataclass
class JacProposal:
    """Lo que se entendió del documento. `None` es «no se leyó»."""

    resolution_number: str | None = None
    signed_date: date | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    certificate_number: str | None = None
    policy_number: str | None = None
    insurer: str | None = None
    dgac_registry: str | None = None
    activity: str | None = None
    authorized_zones: str | None = None
    third_party_cover: bool | None = None
    # LV-665: todos los registros distintos que nombra; con más de uno,
    # `dgac_registry` queda en `None` porque no hay una respuesta.
    dgac_registries: tuple = ()
    # Sólo para cotejar; no se anuncian como «no leídos» porque no suelen venir.
    serial_number: str | None = None
    registration: str | None = None

    def missing(self):
        several = len(self.dgac_registries) > 1
        return [
            name
            for name in READ_FIELDS
            if getattr(self, name) is None and not (several and name == "dgac_registry")
        ]


def spanish_date(text):
    """«24 de diciembre de 2026» a fecha, o `None`."""
    match = SPANISH_DATE.search(text or "")
    if match is None:
        return None
    day, month, year = match.groups()
    number = MONTHS.get(month.lower())
    if number is None:
        return None
    try:
        return date(int(year), number, int(day))
    except ValueError:
        return None


def _only(pattern, text):
    """El único valor distinto que calza, o `None` (cero o varios candidatos)."""
    found = {match.group(1).strip() for match in pattern.finditer(text)}
    return found.pop() if len(found) == 1 else None


def _block_values(text):
    """`{etiqueta: valor}` del bloque de términos; el valor llega hasta la siguiente."""
    marks = list(LABEL_AT.finditer(text))
    values = {}
    for index, mark in enumerate(marks):
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        value = text[mark.end() : end]
        cut = BLOCK_END.search(value)
        if cut:
            value = value[: cut.start()]
        values.setdefault(mark.lastgroup, value.strip(" .;"))
    return values


def _registries(resolved):
    """Todos los registros DGAC distintos del bloque de términos, en orden."""
    marks = list(LABEL_AT.finditer(resolved))
    found = {}
    for index, mark in enumerate(marks):
        if mark.lastgroup != "registry":
            continue
        end = marks[index + 1].start() if index + 1 < len(marks) else len(resolved)
        value = resolved[mark.end() : end]
        cut = BLOCK_END.search(value)
        if cut:
            value = value[: cut.start()]
        match = re.search(REGISTRY_NUMBER, value)
        while match:
            number = match.group(match.lastindex or 0)
            found.setdefault(registry_digits(number), number[:30])
            match = MORE_REGISTRIES.match(value, match.end())
    return tuple(found.values())


def is_strong_match(text, proposal):
    """LV-665: ¿es una resolución JAC aunque se haya cargado como otra cosa?

    Pide la frase de aprobación, el encabezado «RESOLUCIÓN EXENTA» y algo que el
    papel autorice (término de vigencia o algún registro).
    """
    flat = " ".join((text or "").split())
    return bool(
        proposal
        and RECOGNIZED.search(flat)
        and HEADING.search(flat)
        and (proposal.valid_until or proposal.dgac_registries)
    )


def read_resolution(text, signed_date=None):
    """La propuesta de una resolución de seguro RPA, o `None` si no es una."""
    flat = " ".join((text or "").split())
    if not RECOGNIZED.search(flat):
        return None
    heading = HEADING.search(flat)
    # Los términos viven tras «RESUELVO»; los considerandos repiten algunos.
    resolved = flat.split("RESUELVO", 1)[-1]
    block = _block_values(resolved)

    third_party = None
    answer = block.get("third_party", "").lower()
    if re.match(r"s[íi]\b", answer):
        third_party = True
    elif re.match(r"no\b", answer):
        third_party = False

    registries = _registries(resolved)
    insurer = INSURER.search(resolved)

    valid_from = spanish_date(block.get("valid_from"))
    valid_until = spanish_date(block.get("valid_until"))
    if valid_from and valid_until and valid_until < valid_from:
        valid_from = valid_until = None

    return JacProposal(
        resolution_number=heading.group(1) if heading else None,
        signed_date=signed_date,
        valid_from=valid_from,
        valid_until=valid_until,
        certificate_number=_cut(_only(CERTIFICATE, resolved), 50),
        policy_number=_cut(_only(POLICY, resolved), 50),
        insurer=_cut(insurer.group(1).strip() if insurer else None, 150),
        dgac_registry=registries[0] if len(registries) == 1 else None,
        dgac_registries=registries,
        activity=_cut(block.get("activity") or None, 150),
        authorized_zones=_cut(block.get("zones") or None, 300),
        third_party_cover=third_party,
        serial_number=_cut(block.get("serial") or None, 100),
        registration=_cut(block.get("registration") or None, 30),
    )


def _cut(value, length):
    return value[:length] if value else None


def _appearance_text(stream, depth=0):
    """El texto dibujado en la apariencia de una firma (recorre sus XObject)."""
    stream = stream.get_object()
    chunks = []
    if hasattr(stream, "get_data"):
        data = stream.get_data()
        chunks += [
            part.decode("latin-1") for part in re.findall(rb"\(([^()]*)\)\s*Tj", data)
        ]
    resources = stream.get("/Resources")
    if resources is not None and depth < 3:
        objects = resources.get_object().get("/XObject")
        for child in (objects.get_object() if objects is not None else {}).values():
            chunks.append(_appearance_text(child, depth + 1))
    return " ".join(chunks)


def _dates_in(text):
    found = set()
    for match in SIGNATURE_DATE.finditer(text):
        try:
            found.add(date(*(int(part) for part in match.groups())))
        except ValueError:
            continue
    return found


def signature_date(data):
    """La fecha de la firma digital, o `None` si no hay una sola. Nunca levanta."""
    try:
        from pypdf import PdfReader

        shown, signed = set(), set()
        for page in PdfReader(io.BytesIO(data)).pages[:PAGES_TO_READ]:
            shown |= _dates_in(page.extract_text() or "")
            for reference in page.get("/Annots") or []:
                annotation = reference.get_object()
                if annotation.get("/FT") != "/Sig":
                    continue
                appearance = annotation.get("/AP")
                if appearance is not None and "/N" in appearance:
                    shown |= _dates_in(_appearance_text(appearance["/N"]))
                value = annotation.get("/V")
                stamp = re.match(
                    r"D:(\d{4})(\d{2})(\d{2})",
                    str(value.get_object().get("/M", "")) if value else "",
                )
                if stamp:
                    signed.add(date(*(int(part) for part in stamp.groups())))
    except Exception:  # noqa: BLE001 - un PDF raro es «sin fecha», no un error
        logger.info("jac_signature_unreadable", exc_info=True)
        return None
    found = shown or signed
    return found.pop() if len(found) == 1 else None


def resolution_from_pdf(data):
    """La propuesta leída de los bytes de un PDF, o `None` si no se pudo leer."""
    text = text_from_pdf(io.BytesIO(data), pages=PAGES_TO_READ)
    if text is None:
        return None
    return read_resolution(text, signature_date(data))


def recognize_pdf(data):
    """`(propuesta, es_fuerte)` de los bytes de un PDF. Nunca levanta."""
    text = text_from_pdf(io.BytesIO(data), pages=PAGES_TO_READ)
    if text is None:
        return None, False
    proposal = read_resolution(text, signature_date(data))
    return proposal, is_strong_match(text, proposal)


def registry_digits(value):
    """Sólo los dígitos, sin ceros a la izquierda: «N° 1.234» y «RPA-1234» calzan."""
    return re.sub(r"\D", "", value or "").lstrip("0")
