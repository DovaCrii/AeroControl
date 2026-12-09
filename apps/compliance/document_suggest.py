"""LV-482: sugerir el tipo de documento a partir del nombre del archivo.

Función pura, sin base de datos ni vistas: la usará el ayudante de carga (PR C).
Lee **sólo el nombre** del archivo y propone un código de `DocumentType`; nunca
lo aplica. Devuelve `None` cuando no hay una coincidencia clara (ninguna, o dos
tipos distintos a la vez), porque una sugerencia dudosa que alguien acepta sin
mirar es un dato falso en el informe.

Sólo se proponen códigos que existen sembrados (`seed_document_types`) y que
además están entre los candidatos que se le pasan (los tipos activos).
"""

import re
import unicodedata

# (código, patrón que debe calzar, patrón que lo descarta o None). Se evalúan
# sobre el nombre normalizado: minúsculas, sin tildes ni extensión, con los
# separadores convertidos en espacios.
_SEGURO = r"(seguro|poliza|insurance|policy)"
_JAC_PAPER = r"(solicitud|resolucion|aprobacion|aprueba|\bjac\b)"
_RULES = (
    (
        "incident-investigation-record",
        r"(investigacion|investigation).*(incidente|incident)"
        r"|(incidente|incident).*(investigacion|investigation)",
        None,
    ),
    (
        "incident-report",
        r"(incidente|incident)",
        r"(investigacion|investigation)",
    ),
    (
        "jac-insurance-request",
        rf"(solicitud).*{_SEGURO}|{_SEGURO}.*(solicitud)",
        None,
    ),
    (
        "jac-insurance-approval",
        rf"(resolucion|aprobacion|aprueba|\bjac\b).*{_SEGURO}"
        rf"|{_SEGURO}.*(resolucion|aprobacion|aprueba|\bjac\b)",
        r"solicitud",
    ),
    (
        "liability-insurance",
        _SEGURO,
        _JAC_PAPER,
    ),
    (
        "aircraft-registration",
        r"certificado (de )?(inscripcion|registro)"
        r"|inscripcion (rpa|drone|dron)"
        r"|registro nacional (de )?rpa",
        None,
    ),
)


def normalize_filename(filename):
    """Nombre sin carpeta, extensión, tildes ni signos: sólo palabras en minúscula."""
    name = str(filename or "").replace("\\", "/").rsplit("/", 1)[-1]
    stem = name.rsplit(".", 1)[0] if "." in name else name
    decomposed = unicodedata.normalize("NFKD", stem)
    plain = "".join(char for char in decomposed if not unicodedata.combining(char))
    return re.sub(r"[^a-z0-9]+", " ", plain.lower()).strip()


def _candidate_codes(candidates):
    codes = set()
    for candidate in candidates or ():
        code = (
            candidate if isinstance(candidate, str) else getattr(candidate, "code", "")
        )
        if code:
            codes.add(code)
    return codes


def suggest_document_type(filename, candidates):
    """El código de tipo que sugiere el nombre del archivo, o `None`.

    `candidates` son los tipos que se pueden elegir: códigos (`str`) u objetos con
    `.code`. Un tipo que la regla nombra pero no está entre ellos no se propone.
    """
    available = _candidate_codes(candidates)
    if not available:
        return None
    text = normalize_filename(filename)
    if not text:
        return None
    matches = {
        code
        for code, pattern, excluded in _RULES
        if code in available
        and re.search(pattern, text)
        and not (excluded and re.search(excluded, text))
    }
    if len(matches) == 1:
        return matches.pop()
    return None
