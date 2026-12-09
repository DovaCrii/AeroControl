"""LV-251: qué cambió entre dos informes.

Pedido del usuario el 2026-09-08, junto con la forma de editar el informe: *"una
mejor forma de editar y revisar el informe completo, lo que se modifica y los
cambios más claro"*. La edición se entregó entonces (`LV-227`, la narrativa) y
**"ver los cambios" quedó pendiente** — la vista del informe prometía "comparar" y
no había ninguna. Se retomó en el plan de mejora del 2026-09-23.

**Compara payloads congelados, nunca recalcula.** Un informe es su payload: lo que
dijo cuando se emitió. Recalcular cualquiera de los dos para compararlos mediría la
base de hoy contra la de hoy, y "qué cambió" pasaría a ser siempre "nada". Es la
misma razón por la que `ReportRun` existe.

Dos preguntas distintas, y la vista ofrece las dos:

* **La revisión contra la anterior del mismo mes**: qué corrigió la revisión. Es lo
  que hay que poder mostrar cuando alguien pregunta por qué el informe de agosto
  tiene una revisión 1.
* **El mes contra el mes anterior**: cómo se movió la operación. Es lo que se lee en
  una reunión de gestión.
"""

from django.utils.translation import gettext, gettext_lazy as _

#: Los indicadores del payload, en el orden en que el informe los presenta.
#:
#: ⚠️ **Declarados, no descubiertos del payload.** Recorrer `payload["kpis"]` daría
#: las claves en un orden arbitrario y con su nombre técnico; y un indicador nuevo
#: que entre al builder sin su rótulo acá aparecería como `permits_expiring_45d` en
#: una pantalla en español. `test_every_kpi_has_a_label` cruza las dos listas.
KPI_LABELS = [
    ("cost_centres_with_operation", _("Sites with operation")),
    ("cost_centres_without_permit", _("Sites without a permit in force")),
    ("permits_in_force", _("Permits in force")),
    # LV-378: las llaves nuevas. Un informe anterior al diseño 2 no las trae y se
    # muestra «—», no cero: `None` no es cero.
    ("permits_in_force_operating", _("Permits in force at sites with operation")),
    ("permits_in_force_outside", _("Permits in force at sites without operation")),
    ("permits_awaiting", _("Permits awaiting the DGAC")),
    # LV-459: las llaves del cruce con la app.
    (
        "permits_awaiting_operating",
        _("Permits awaiting the DGAC, sites with operation"),
    ),
    ("permits_awaiting_requests", _("Requests filed in SIGO without a permit")),
    ("permits_not_started", _("Permits approved, not yet in force")),
    ("permits_lapsed", _("Permits lapsed and not closed")),
    ("permits_expiring_30d", _("Permits expiring within 30 days")),
    (
        "permits_expiring_30d_operating",
        _("Permits expiring within 30 days, sites with operation"),
    ),
    ("permits_expiring_60d", _("Permits expiring within 60 days")),
    (
        "permits_expiring_60d_operating",
        _("Permits expiring within 60 days, sites with operation"),
    ),
    ("incidents", _("Incidents in the period")),
    ("incidents_open", _("Incidents still open")),
    # LV-463: las llaves de la flota y los incidentes. Un informe anterior no las trae
    # y se muestra «—».
    ("incidents_with_damage", _("Incidents with property damage")),
    ("incidents_with_injuries", _("Incidents with injuries")),
    ("aircraft_total", _("Aircraft in the fleet at the cutoff")),
    ("aircraft_not_operational", _("Aircraft not operational")),
    ("aircraft_without_permit", _("Aircraft not named by a permit in force")),
    ("fleet_total", _("Aircraft on the register")),
    ("fleet_flyable", _("Aircraft available")),
    ("insurance_up_to_date", _("JAC insurance up to date")),
    ("insurance_missing", _("JAC insurance with no date on file")),
    ("insurance_lapsed", _("JAC insurance lapsed")),
    ("operators_total", _("Operators on the register")),
    ("operators_credentialed", _("DGAC credential in force")),
    ("credentials_missing", _("DGAC credential with no date on file")),
    ("credentials_lapsed", _("DGAC credential lapsed")),
]


def _value(payload, key):
    """El valor de un indicador, o `None` si ese payload no lo trae.

    `None` y no cero: un informe congelado antes de que un indicador existiera **no
    dice** que valía cero, no dice nada. Mostrar un cero ahí inventaría un dato en
    una comparación que va a leer quien firma.
    """
    leaf = (payload or {}).get("kpis", {}).get(key)
    if isinstance(leaf, dict):
        return leaf.get("value")
    return leaf


def compare_kpis(before, after):
    """Una fila por indicador: antes, después, diferencia y si cambió."""
    rows = []
    for key, label in KPI_LABELS:
        old, new = _value(before, key), _value(after, key)
        numeric = isinstance(old, (int, float)) and isinstance(new, (int, float))
        rows.append(
            {
                "key": key,
                "label": label,
                "before": old,
                "after": new,
                "delta": (new - old) if numeric else None,
                "changed": old != new,
            }
        )
    return rows


def layout_of(payload):
    """El diseño con el que se emitió un informe: `1` si el payload no lo declara."""
    return ((payload or {}).get("meta") or {}).get("layout") or 1


def layout_change(before, after):
    """`(antes, ahora)` si los dos informes se emitieron con diseños distintos.

    Sin esto, comparar el informe de corte anticipado con su cierre muestra cifras
    que se mueven por **cómo se cuentan** y no sólo por lo que pasó en la operación.
    """
    old, new = layout_of(before), layout_of(after)
    return (old, new) if old != new else None


def _folios(payload, *, in_force):
    return {
        row.get("folio")
        for row in (payload or {}).get("permits") or []
        if bool(row.get("in_force")) is in_force and row.get("folio")
    }


def compare_permits(before, after):
    """Qué permisos entraron y salieron de cada bloque, por folio.

    Por folio y no por posición: la tabla se ordena por vencimiento, así que un
    permiso que sólo cambió de fecha se movería de fila sin haber entrado ni salido.
    """
    result = {}
    for block, in_force in (("in_force", True), ("awaiting", False)):
        old, new = _folios(before, in_force=in_force), _folios(after, in_force=in_force)
        result[block] = {
            "added": sorted(new - old),
            "removed": sorted(old - new),
        }
    return result


DRONE_STATE_LABELS = {
    "can_operate": _("can operate"),
    "no_permit": _("operational, no permit names it"),
    "grounded": _("not operational"),
    None: _("not in the fleet"),
}


def compare_flight(before, after):
    """LV-477 (6): lo que el diseño 3 agrega a la pregunta «¿puede volar?», lado a lado.

    Sólo si **los dos** informes son del diseño 3 con flota (`None` si no: un informe
    anterior no tiene estas cifras y no se inventan). Devuelve
    `{sites, drones, drone_changes, enabled_until}`:

    - `sites` y `drones`: `(antes, ahora)` de «faenas que pueden volar» y «drones que
      pueden operar»;
    - `drone_changes`: `[(matrícula, estado antes, estado ahora)]` de los que cambiaron;
    - `enabled_until`: `[(faena, antes, ahora)]` de las faenas cuya fecha «habilitada
      hasta» cambió.
    """
    from apps.reporting import fleet_sheet, summary

    if not (fleet_sheet.has_layout3(before) and fleet_sheet.has_layout3(after)):
        return None

    def states(payload):
        out = {}
        for site in fleet_sheet.habilitation_rows(payload):
            for drone in site["drones"]:
                if drone["registration"]:
                    out[drone["registration"]] = drone["state"]
        # Los sin faena no están en las filas de la hoja: salen de la flota.
        for row in (payload.get("fleet_status") or {}).get("rows") or []:
            reg = row.get("registration")
            if reg and reg not in out:
                if row.get("reasons"):
                    out[reg] = "grounded"
                else:
                    out[reg] = (
                        "can_operate"
                        if fleet_sheet.can_operate_row(row)
                        else "no_permit"
                    )
        return out

    def until(payload):
        return {
            row.get("code"): row.get("enabled_until")
            for row in payload.get("cost_centres") or []
        }

    old_states, new_states = states(before), states(after)
    old_until, new_until = until(before), until(after)
    return {
        "sites": (
            fleet_sheet.flight_summary(before)["flying"],
            fleet_sheet.flight_summary(after)["flying"],
        ),
        "drones": (
            summary.drone_figures(before)["can_operate"],
            summary.drone_figures(after)["can_operate"],
        ),
        "drone_changes": [
            (
                reg,
                DRONE_STATE_LABELS[old_states.get(reg)],
                DRONE_STATE_LABELS[new_states.get(reg)],
            )
            for reg in sorted(set(old_states) | set(new_states))
            if old_states.get(reg) != new_states.get(reg)
        ],
        "enabled_until": [
            (code, old_until.get(code), new_until.get(code))
            for code in sorted(set(old_until) | set(new_until), key=str)
            if old_until.get(code) != new_until.get(code)
        ],
    }


def _manual_note_label(run):
    """LV-478: el rótulo cita la sección del Manual **del diseño del informe** (5; 4 en el
    diseño 3, donde el plan pasó a ser el Anexo B)."""
    from apps.reporting.fleet_sheet import manual_section_number

    return gettext("Note on the Manual (section %(section)d)") % {
        "section": manual_section_number(run.payload)
    }


def compare_narrative(before_run, after_run):
    """Los bloques escritos a mano que cambiaron: hallazgos, observación, acciones.

    Se comparan **enteros** y se muestran lado a lado, en vez de un diff palabra por
    palabra: son textos cortos que se leen completos, y un diff de caracteres sobre
    un párrafo en español es más difícil de leer que los dos párrafos.
    """

    def findings(run):
        return [
            f"{item.get('title', '')} — {item.get('text', '')}".strip(" —")
            for item in (run.findings or [])
        ]

    def actions(run):
        return [
            " · ".join(
                part
                for part in (item.get("action"), item.get("owner"), item.get("due"))
                if part
            )
            for item in (run.actions or [])
        ]

    def site_notes(run):
        # LV-477 (6): la nota de la faena se imprime en el informe y es texto escrito.
        return [
            f"{row.get('code')}: {row.get('note')}"
            for row in (run.payload or {}).get("cost_centres") or []
            if row.get("note")
        ]

    blocks = [
        ("findings", _("Findings"), findings(before_run), findings(after_run)),
        (
            "manual_note",
            _manual_note_label(after_run),
            [before_run.manual_note] if before_run.manual_note else [],
            [after_run.manual_note] if after_run.manual_note else [],
        ),
        (
            "site_notes",
            _("Notes of the cost centres"),
            site_notes(before_run),
            site_notes(after_run),
        ),
        (
            "period_note",
            _("Note for the period"),
            [before_run.period_note] if before_run.period_note else [],
            [after_run.period_note] if after_run.period_note else [],
        ),
        (
            "actions",
            _("Actions required this month"),
            actions(before_run),
            actions(after_run),
        ),
    ]
    return [
        {"key": key, "label": label, "before": old, "after": new}
        for key, label, old, new in blocks
        if old != new
    ]


def baselines_for(run):
    """Los dos puntos de comparación posibles para `run`, o `None` si no existen.

    La revisión anterior es la **inmediatamente** anterior, no la cero: es la que
    esta revisión corrigió. El mes anterior es su revisión **aprobada** (LV-477; sin
    aprobada, la última congelada y sólo al final un borrador): la «más alta» podía ser
    un borrador en edición que nadie emitió.
    """
    from apps.reporting.models import ReportRun

    previous_revision = (
        ReportRun.objects.filter(period=run.period, revision__lt=run.revision)
        .order_by("-revision")
        .first()
    )
    # LV-477 (7b): el aprobado (o, sin él, el último congelado), no un borrador.
    previous_month = ReportRun.previous_month_run(run.period)
    return {"revision": previous_revision, "month": previous_month}
