"""`LV-668` · Cuál es el documento vigente de una serie de la aeronave.

Una «serie» es un tipo de documento que se **renueva**: la resolución de la JAC, el
certificado de inscripción y la inspección del dron. De cada una manda un solo papel por
aeronave, y uno anterior que venció deja de ser un problema cuando hay otro que sigue en
vigor. Los demás tipos no son series y se leen como siempre.

`pick_current` es una función pura (sin consultas) para que «no operativo», el informe al
corte y la conciliación elijan el mismo papel.
"""

from datetime import date

AIRCRAFT_SERIES_CODES = frozenset(
    {"jac-insurance-approval", "aircraft-registration", "drone-inspection"}
)


def _rank(document):
    return (
        document.is_current_version,
        document.expiry_date is None,  # sin vencimiento: no vence, llega más lejos
        document.expiry_date or date.min,
        document.issue_date or date.min,
        document.created_at,
        str(document.pk),  # desempate estable
    )


def pick_current(documents):
    """El vigente entre los documentos de UNA serie de UNA aeronave; `None` si no hay.

    Orden: versión vigente, vencimiento más lejano (`None` no vence), emisión más
    reciente y fecha de carga.
    """
    return max(documents, key=_rank, default=None)


def without_renewed(documents, today):
    """Los documentos de UNA aeronave sin los vencidos que su serie ya renovó.

    Un vencido de una serie deja de contar si hay otro de la misma en vigor (sin
    vencimiento o que no ha vencido). Los demás tipos pasan tal cual.
    """

    def in_force(document):
        return document.expiry_date is None or document.expiry_date >= today

    renewed = {
        document.doc_type.code
        for document in documents
        if document.doc_type.code in AIRCRAFT_SERIES_CODES and in_force(document)
    }
    return [
        document
        for document in documents
        if in_force(document) or document.doc_type.code not in renewed
    ]
