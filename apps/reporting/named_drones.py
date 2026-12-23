"""Diseño 5: cuántos drones tiene cada CC y qué matrículas nombra cada permiso.

Funciones puras. Las matrículas de un permiso son las que el permiso registra
(`FlightPermission.aircraft_fleet`, en las filas del payload): nunca se infieren. Una solicitud
presentada en SIGO sin permiso creado no registra matrículas, y se dice así.
"""

#: Estado de cada entrada, en el orden en que se listan.
STATES = ("in_force", "upcoming", "requested", "filed")


def collect(payload, linked):
    """`{código de CC: {"drones": [matrículas vinculadas], "permits": [...]}}`.

    `linked` es `{código: [matrículas]}` de los drones vinculados al corte. Entran los CC con
    operación, los que tienen drones vinculados y los que tienen un permiso vivo o en trámite.
    """
    entries = {}

    def add(row, state):
        entries.setdefault(row["cost_centre"], []).append(
            {
                "folio": row.get("folio"),
                "state": state,
                "until": row.get("valid_until"),
                "aircraft": sorted(row.get("aircraft") or []),
            }
        )

    for row in payload.get("permits") or []:
        if row.get("in_force"):
            add(row, "in_force")
        elif row.get("status") == "requested":
            add(row, "requested")
    for row in payload.get("upcoming_permits") or []:
        add(row, "upcoming")
    for row in payload.get("filed_requests") or []:
        add(row, "filed")

    codes = {c["code"] for c in payload.get("cost_centres") or []}
    codes |= set(linked) | set(entries)
    return {
        code: {
            "drones": sorted(linked.get(code, [])),
            "permits": sorted(
                entries.get(code, []),
                key=lambda e: (
                    STATES.index(e["state"]),
                    e["until"] or "",
                    e["folio"] or "",
                ),
            ),
        }
        for code in sorted(codes)
    }


def lines(site_drones, code):
    """Las líneas de un CC: una por permiso o solicitud, y las de los drones que sobran.

    `without`: vinculados al CC que ningún permiso vigente, por iniciar ni en trámite nombra.
    `elsewhere`: nombrados sólo por un permiso de otro CC.
    """
    own = site_drones[code]
    named_here = {a for e in own["permits"] for a in e["aircraft"]}
    elsewhere = {}
    for other, site in site_drones.items():
        if other == code:
            continue
        for entry in site["permits"]:
            for registration in entry["aircraft"]:
                elsewhere.setdefault(registration, []).append(
                    f"{entry['folio']} ({other})"
                )
    out = [dict(entry) for entry in own["permits"]]
    other_named = [
        (registration, sorted(elsewhere[registration]))
        for registration in own["drones"]
        if registration not in named_here and registration in elsewhere
    ]
    if other_named:
        out.append({"state": "elsewhere", "drones": other_named})
    without = [r for r in own["drones"] if r not in named_here and r not in elsewhere]
    if without:
        out.append({"state": "without", "aircraft": without})
    return out
