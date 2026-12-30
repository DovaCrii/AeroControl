"""LV-472 (PR1): los datos del rediseño «Habilitación por Centro de Costo» en el payload.

1. Con base de datos: `build()` escribe `meta.layout = 3` y, sólo en los payloads nuevos,
   `named_in` / `named_until` / `named_elsewhere` por dron y `enabled_until` /
   `permit_matrix` por faena, sin consultas nuevas (`test_monthly_query_budget`).
2. Las invariantes I14 e I15, cada regla rota una vez.
3. Los informes congelados no cambian: ni llaves, ni invariantes, ni filas dibujables.

Datos ficticios (CC-T*, RPA-T*, JEJ-T-*); el corte es fijo (la fecha es andamio, LV-223).
"""

# ruff: noqa: F811

import json
from datetime import date, datetime, timezone as dt_timezone
from pathlib import Path

import pytest
from django.utils import translation

from apps.core.testing import pin_now
from apps.operations.models import FlightPermission
from apps.registry.models import Aircraft, CostCenter
from apps.reporting import fleet_sheet, invariants
from apps.reporting.builder import build
from apps.reporting.fleet_sheet import action_rows, habilitation_rows
from apps.reporting.printed_sheets import printed
from apps.reporting.manual_case import (
    CUTOFF,
    PERIOD,
    aircraft as make_aircraft,
    at,
    born,
    operator as make_operator,
)
from apps.reporting.test_lv472_habilitation import (  # noqa: F401  (fixtures y datos)
    heavy_payload,
    make_payload,
    payload,
)

SNAPSHOTS = Path(__file__).parent / "snapshots"
BUILT = datetime(2026, 12, 1, 15, 0, tzinfo=dt_timezone.utc)
FAR = date(2027, 6, 30)

NEW_FLEET_KEYS = {"named_in", "named_until", "named_elsewhere"}
NEW_CENTRE_KEYS = {"enabled_until", "permit_matrix"}


# -- PR1: el payload (con base de datos) ---------------------------------------------


@pytest.fixture
def december(monkeypatch):
    pin_now(monkeypatch, BUILT)
    with translation.override("en"):
        yield


def _site(code):
    return CostCenter.objects.create(
        code=code, name=f"Faena {code}", operates_flights=True
    )


def _drone(site, n):
    item = make_aircraft(f"RPA-T{n}", site)
    Aircraft.objects.filter(pk=item.pk).update(insurance_expiry=FAR)
    return item


def _permit(site, until, aircraft=(), operators=()):
    permit = FlightPermission.objects.create(
        cost_center=site,
        purpose="photogrammetry",
        status=FlightPermission.STATUS_APPROVED,
        location="Sector ficticio",
        area_type="unpopulated",
        valid_from=date(2026, 10, 15),
        valid_until=until,
    )
    permit.aircraft_fleet.set(aircraft)
    permit.operators.set(operators)
    born(permit, at(date(2026, 10, 2)))
    return permit


@pytest.fixture
def world(db, december):
    """CC-T1: dos permisos (vencen 10-01 y 01-03) que nombran a RPA-T1 y RPA-T2; RPA-T3 es
    de CC-T1 pero lo nombra el permiso de CC-T2; CC-T3 sin permiso."""
    one, two, three = _site("CC-T1"), _site("CC-T2"), _site("CC-T3")
    t1, t2, t3, _t4 = (_drone(one, 1), _drone(one, 2), _drone(one, 3), _drone(two, 4))
    people = [make_operator(f"T{n}", one) for n in (1, 2, 3)]
    first = _permit(one, date(2027, 1, 10), [t1], people[:1])
    second = _permit(one, date(2027, 3, 1), [t1, t2], people)
    elsewhere = _permit(two, date(2027, 2, 1), [t3], people[:2])
    return {
        "first": first.internal_folio,
        "second": second.internal_folio,
        "elsewhere": elsewhere.internal_folio,
        "sites": (one, two, three),
    }


def _build():
    return build(PERIOD, cutoff=CUTOFF)[0]


class TestThePayloadSaysWhoNamesWhom:
    def test_a_new_payload_carries_the_layout_three_keys(self, world):
        assert _build()["meta"]["layout"] >= 3  # LV-525: hoy 4, con las mismas llaves

    def test_each_drone_carries_the_permits_that_name_it(self, world):
        rows = {r["registration"]: r for r in _build()["fleet_status"]["rows"]}

        t1, t2, t3, t4 = (rows[f"RPA-T{n}"] for n in (1, 2, 3, 4))
        assert t1["named_in"] == sorted([world["first"], world["second"]])
        assert t1["named_until"] == "2027-03-01"  # la más tardía, no la primera
        assert t1["named_elsewhere"] == []
        assert (t2["named_in"], t2["named_until"]) == ([world["second"]], "2027-03-01")
        assert t3["named_in"] == [] and t3["named_until"] is None
        assert t3["named_elsewhere"] == [world["elsewhere"]]
        assert t3["permit"] is None  # nombrado en OTRA faena: no puede operar acá
        assert (t4["named_in"], t4["named_elsewhere"]) == ([], [])

    def test_each_site_carries_enabled_until_as_the_latest_expiry(self, world):
        centres = {c["code"]: c for c in _build()["cost_centres"]}

        one, two, three = (centres[c] for c in ("CC-T1", "CC-T2", "CC-T3"))
        assert one["enabled_until"] == "2027-03-01"
        assert one["next_expiry"] == "2027-01-10"  # el mínimo sigue siendo la urgencia
        assert two["enabled_until"] == "2027-02-01"
        assert three["enabled_until"] is None  # sin permiso: no hay fecha, no 0

    def test_the_matrix_exists_only_with_two_permits_and_names_no_one(self, world):
        centres = {c["code"]: c for c in _build()["cost_centres"]}

        assert centres["CC-T1"]["permit_matrix"] == [
            {
                "folio": world["first"],
                "valid_until": "2027-01-10",
                "aircraft": ["RPA-T1"],
                "operators_count": 1,
            },
            {
                "folio": world["second"],
                "valid_until": "2027-03-01",
                "aircraft": ["RPA-T1", "RPA-T2"],
                "operators_count": 3,
            },
        ]
        assert centres["CC-T2"]["permit_matrix"] == []
        assert centres["CC-T3"]["permit_matrix"] == []
        assert "Persona" not in json.dumps(centres["CC-T1"]["permit_matrix"])

    def test_the_whole_new_payload_balances_and_draws_rows(self, world):
        payload = _build()

        assert invariants.violations(payload) == []
        sites = {row["code"]: row for row in habilitation_rows(payload)}
        assert sites["CC-T1"]["can_operate_count"] == 2  # RPA-T1 y RPA-T2
        assert sites["CC-T1"]["drones_total"] == 3
        assert sites["CC-T1"]["verdict"] == "partial"
        assert sites["CC-T3"]["verdict"] == "no_permit"
        by_registration = {
            d["registration"]: d for d in sites["CC-T1"]["drones"] if d["registration"]
        }
        assert by_registration["RPA-T3"]["named_elsewhere_in"] == ["CC-T2"]

    def test_without_fleet_nothing_new_is_written_per_drone(self, db, december):
        _site("CC-T1")

        payload = _build()

        assert payload["fleet_status"]["rows"] == []
        assert habilitation_rows(payload)[0]["drones"] == []


# -- Las invariantes I14 e I15 --------------------------------------------------------


def habilitation_codes(data):
    return [code for code, _ in invariants._habilitation_violations(data)]


class TestInvariantI14:
    def test_a_coherent_payload_passes(self, payload):
        assert habilitation_codes(payload) == []

    def test_the_sites_must_add_up_to_the_drones_that_can_operate(self, payload):
        # una fila marcada «puede operar» sin permiso que la nombre rompe la cuenta
        row = next(
            r for r in payload["fleet_status"]["rows"] if r["registration"] == "RPA-T1"
        )
        row["permit"] = None

        assert "I14" in habilitation_codes(payload)

    def test_a_drone_that_can_operate_needs_a_naming_permit(self, payload):
        row = next(
            r for r in payload["fleet_status"]["rows"] if r["registration"] == "RPA-T3"
        )
        row["named_in"] = []

        assert "I14" in habilitation_codes(payload)

    def test_named_until_must_be_the_latest_of_those_permits(self, payload):
        row = next(
            r for r in payload["fleet_status"]["rows"] if r["registration"] == "RPA-T9"
        )
        row["named_until"] = "2026-12-05"  # el primer permiso, no el último

        assert "I14" in habilitation_codes(payload)

    def test_named_until_cannot_be_before_the_cutoff(self, payload):
        row = next(
            r for r in payload["fleet_status"]["rows"] if r["registration"] == "RPA-T3"
        )
        row["named_until"] = "2026-11-29"

        assert "I14" in habilitation_codes(payload)

    def test_enabled_until_must_be_the_latest_of_the_sites_permits(self, payload):
        centre = next(c for c in payload["cost_centres"] if c["code"] == "CC-T7")
        centre["enabled_until"] = centre["next_expiry"]  # el mínimo en vez del máximo

        assert "I14" in habilitation_codes(payload)

    def test_enabled_until_cannot_be_before_the_cutoff(self, payload):
        centre = next(c for c in payload["cost_centres"] if c["code"] == "CC-T1")
        centre["enabled_until"] = "2026-11-01"
        for p in payload["permits"]:
            if p["cost_centre"] == "CC-T1":
                p["valid_until"] = "2026-11-01"

        assert "I14" in habilitation_codes(payload)

    def test_a_site_outside_the_sheet_does_not_break_the_total(self, payload):
        # una faena con drones que la hoja no lista (sin operación): sólo la suma puede bajar
        payload["cost_centres"] = [
            c for c in payload["cost_centres"] if c["code"] != "CC-T7"
        ]

        assert "I14" not in habilitation_codes(payload)


class TestInvariantI15:
    def test_a_missing_row_is_caught(self, payload, monkeypatch):
        rows = action_rows(payload)
        monkeypatch.setattr(
            fleet_sheet,
            "action_rows",
            lambda _p: [r for r in rows if r["registration"] != "RPA-T6"],
        )

        assert ("I15", {"missing": 1, "repeated": 0, "extra": 0}) in (
            invariants._habilitation_violations(payload)
        )

    def test_a_missing_site_row_is_caught(self, payload, monkeypatch):
        rows = action_rows(payload)
        monkeypatch.setattr(
            fleet_sheet,
            "action_rows",
            lambda _p: [r for r in rows if r["kind"] != "site_no_permit"],
        )

        found = dict(invariants._habilitation_violations(payload))

        assert found["I15"]["missing"] == 2

    def test_a_repeated_row_is_caught(self, payload, monkeypatch):
        rows = action_rows(payload)
        monkeypatch.setattr(fleet_sheet, "action_rows", lambda _p: rows + [rows[-1]])

        assert (
            dict(invariants._habilitation_violations(payload))["I15"]["repeated"] == 1
        )

    def test_a_row_that_should_not_be_there_is_caught(self, payload, monkeypatch):
        rows = action_rows(payload)
        extra = {
            **rows[0],
            "registration": "RPA-T1",
            "kind": "grounded",
        }  # puede operar
        monkeypatch.setattr(fleet_sheet, "action_rows", lambda _p: rows + [extra])

        assert dict(invariants._habilitation_violations(payload))["I15"]["extra"] == 1

    def test_the_real_list_passes(self, payload):
        assert "I15" not in habilitation_codes(payload)

    def test_the_messages_are_written(self, payload, monkeypatch):
        rows = action_rows(payload)
        monkeypatch.setattr(fleet_sheet, "action_rows", lambda _p: rows[1:])
        payload["fleet_status"]["rows"][0]["permit"] = None

        with translation.override("en"):
            texts = invariants._habilitation_violations(payload)
            messages = [invariants._message(code, data) for code, data in texts]

        assert any(m.startswith("The habilitation figures") for m in messages)
        assert any(m.startswith("The list of what to resolve") for m in messages)
        with translation.override("es"):
            assert invariants._message(
                "I15", {"missing": 1, "repeated": 0, "extra": 2}
            ) == (
                "La lista de lo que hay que resolver no cubre exactamente la flota y las "
                "faenas: faltan 1, se repiten 0 y sobran 2."
            )


# -- Los informes congelados no cambian -----------------------------------------------

# LV-473: el snapshot del diseño 3 (`payload_2026_11_layout3.json`) es nuevo y trae
# justamente las llaves nuevas; los congelados son todos los demás.
FROZEN = sorted(
    path
    for path in SNAPSHOTS.glob("payload_*.json")
    if "layout3" not in path.name and "_v5" not in path.name
)


def _prints_the_same(repo, name):
    """¿Es un snapshot HTML que existe en los dos lados e imprime exactamente lo mismo?"""
    import subprocess

    path = repo / name
    if not (name.startswith("apps/reporting/snapshots/") and name.endswith(".html")):
        return False
    if not path.is_file():
        return False
    before = subprocess.run(
        ["git", "show", f"origin/main:{name}"],
        cwd=repo,
        capture_output=True,
        check=True,
    ).stdout.decode("utf-8")
    return printed(before) == printed(path.read_text("utf-8"))


class TestFrozenReportsDoNotChange:
    def test_there_are_frozen_payloads_to_check(self):
        assert len(FROZEN) >= 4

    @pytest.mark.parametrize("path", FROZEN, ids=lambda p: p.name)
    def test_a_frozen_payload_has_none_of_the_new_keys(self, path):
        data = json.loads(path.read_text("utf-8"))

        assert (data.get("meta") or {}).get("layout", 1) <= 2
        for row in (data.get("fleet_status") or {}).get("rows") or []:
            assert not NEW_FLEET_KEYS & set(row)
        for row in data.get("cost_centres") or []:
            assert not NEW_CENTRE_KEYS & set(row)

    @pytest.mark.parametrize("path", FROZEN, ids=lambda p: p.name)
    def test_the_new_invariants_and_rows_ignore_a_frozen_payload(self, path):
        data = json.loads(path.read_text("utf-8"))

        codes = {code for code, _ in invariants.violations(data)}

        assert not codes & {"I14", "I15"}
        assert habilitation_rows(data) == []
        assert action_rows(data) == []

    def test_a_layout_two_payload_with_the_new_keys_is_still_ignored(self, payload):
        payload["meta"]["layout"] = 2

        assert habilitation_codes(payload) == []
        assert habilitation_rows(payload) == []
        assert action_rows(payload) == []

    def test_the_v2_sheets_and_snapshots_are_byte_identical_to_main(self):
        """Compara con git: ni los snapshots v2, ni lo que imprimen sus HTML, ni el CSS v2
        cambian. De un snapshot HTML modificado sólo cuenta lo impreso (`printed_sheets.py`)."""
        import subprocess

        repo = Path(__file__).resolve().parents[2]
        watched = [
            "apps/reporting/snapshots",
            # LV-474: el snapshot del diseño 3 se regenera con su hoja 2; no es un congelado.
            ":(exclude)apps/reporting/snapshots/*layout3*",
            # LV-523: los goldens de las **exportaciones** (catastro, cumplimiento, tareas) se
            # regeneran a propósito (tipos reales en el XLSX, membrete del Word, fechas
            # DD-MM-AAAA). Lo congelado es el informe mensual: `monthly_*`, `payload_*`, `brief_*`.
            ":(exclude)apps/reporting/snapshots/exports/*",
            # LV-662: el HTML del diseño 5 cambia a propósito (el Anexo B ya no dice «Cumplida»);
            # no es del diseño 2 y lo vigila su propia instantánea (`test_lv529_layout5.py`).
            ":(exclude)apps/reporting/snapshots/monthly_2026_12_v5.html",
            "templates/reporting/v2",
            "static/css/report-a4-v2.css",
        ]
        try:
            changed = subprocess.run(
                # LV-473: `--diff-filter=MDRT` (modificados, borrados, renombrados o de otro
                # tipo): un snapshot **agregado** (el del diseño 3) no cambia a ninguno.
                [
                    "git",
                    "diff",
                    "--name-only",
                    "--diff-filter=MDRT",
                    "origin/main",
                    "--",
                    *watched,
                ],
                cwd=repo,
                capture_output=True,
                text=True,
                check=True,
            ).stdout.split()
        except (OSError, subprocess.CalledProcessError):  # pragma: no cover
            pytest.skip("sin git u origen en este entorno")

        changed = [name for name in changed if not _prints_the_same(repo, name)]

        assert changed == []


def test_the_heavy_payload_balances():
    assert invariants._habilitation_violations(heavy_payload()) == []
