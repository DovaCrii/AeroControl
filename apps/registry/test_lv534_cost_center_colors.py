"""LV-534: cada Centro de Costo tiene un color guardado y distinguible, hasta 20 activos."""

import colorsys
import importlib
import importlib.util
import re
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace

import pytest
from django.apps import apps as django_apps
from django.db import IntegrityError, connection, transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.core.testing import login_as
from apps.operations.models import FlightPermission
from apps.registry.models import CostCenter

ROOT = Path(__file__).resolve().parents[2]
TECH = (ROOT / "static" / "css" / "tech.css").read_text(encoding="utf-8")
CSS_FILES = [
    str(ROOT / "static" / "css" / name)
    for name in ("app.css", "identity.css", "tech.css")
]


def _cc(number, **kwargs):
    return CostCenter.objects.create(code=f"CC{number:03d}", name="Faena", **kwargs)


def _restore(center):
    """Como `RegistryRestore`: sólo `is_active` en `update_fields`."""
    center.is_active = True
    center.save(update_fields=["is_active", "updated_at"])
    center.refresh_from_db()


def _archive(center):
    center.is_active = False
    center.save(update_fields=["is_active", "updated_at"])
    center.refresh_from_db()


@pytest.mark.django_db
def test_twenty_get_different_slots_and_the_twenty_first_stays_neutral():
    centers = [_cc(n) for n in range(1, 22)]

    assert [c.color_slot for c in centers] == [*range(1, 21), None]
    assert [c.color_tone for c in (centers[0], centers[19], centers[20])] == [
        "cc-s1",
        "cc-s20",
        "",
    ]


@pytest.mark.django_db
def test_archiving_keeps_the_slot_and_frees_it_for_a_new_one():
    first, second = _cc(1), _cc(2)

    _archive(first)

    assert first.color_slot == 1
    assert _cc(3).color_slot == 1
    assert second.color_slot == 2


@pytest.mark.django_db
def test_reactivating_keeps_a_free_slot_and_moves_off_a_taken_one():
    first, second = _cc(1), _cc(2)
    _archive(second)
    _restore(second)
    assert second.color_slot == 2

    _archive(first)
    _cc(3)  # toma la casilla 1
    _restore(first)

    assert first.color_slot == 3


@pytest.mark.django_db
def test_an_ordinary_edit_never_changes_the_slot():
    _cc(1)
    second = _cc(2)

    second.name = "Otro nombre"
    second.save()
    second.refresh_from_db()

    assert second.color_slot == 2


@pytest.mark.django_db
def test_the_database_refuses_a_repeated_or_out_of_range_slot():
    first, second = _cc(1), _cc(2)

    for value in (first.color_slot, 21, 0):
        with pytest.raises(IntegrityError), transaction.atomic():
            CostCenter.objects.filter(pk=second.pk).update(color_slot=value)

    # Un archivado sí puede compartir casilla con un activo.
    CostCenter.objects.filter(pk=second.pk).update(is_active=False, color_slot=1)


@pytest.mark.django_db
def test_the_data_migration_numbers_the_active_ones_by_age_and_reverses():
    module = importlib.import_module(
        "apps.registry.migrations.0048_assign_cost_center_color_slots"
    )
    editor = SimpleNamespace(connection=connection)
    centers = [_cc(n) for n in range(1, 23)]
    base = timezone.now()
    for index, center in enumerate(centers):
        # El último creado es el más antiguo: manda `created_at`, no el código.
        CostCenter.objects.filter(pk=center.pk).update(
            created_at=base - timedelta(minutes=index), color_slot=None
        )
    CostCenter.objects.filter(pk=centers[-1].pk).update(is_active=False)

    module.assign(django_apps, editor)

    slots = dict(CostCenter.objects.values_list("code", "color_slot"))
    assert slots["CC022"] is None  # archivado
    assert [slots[f"CC{n:03d}"] for n in (21, 20, 2)] == [1, 2, 20]
    assert slots["CC001"] is None  # el 21º activo

    module.clear(django_apps, editor)
    assert not CostCenter.objects.filter(color_slot__isnull=False).exists()


@pytest.mark.django_db
def test_the_slot_is_not_a_field_a_person_sees_or_edits():
    center = _cc(1)

    html = (
        login_as("view_costcenter")
        .get(reverse("costcenter-detail", args=[center.pk]))
        .content.decode()
    )

    assert CostCenter._meta.get_field("color_slot").editable is False
    assert "olor slot" not in html
    assert 'id-ref--cc cc-s1 cc-chip"' in html


@pytest.mark.django_db
def test_the_permit_list_and_the_cost_center_list_draw_the_stored_tone():
    _cc(1)
    center = _cc(2)
    FlightPermission.objects.create(
        cost_center=center,
        permission_number="PERM-534",
        purpose="photogrammetry",
        valid_from=timezone.localdate(),
        valid_until=timezone.localdate() + timedelta(days=20),
        location="Faena ficticia",
    )
    client = login_as("view_flightpermission", "view_costcenter")

    permits = client.get(reverse("permission-list")).content.decode()
    centers = client.get(reverse("costcenter-list")).content.decode()

    assert 'id-ref--cc cc-s2 cc-chip"' in permits
    assert 'id-ref--cc cc-s1 cc-chip"' in centers


@pytest.mark.django_db
def test_the_panel_draws_the_tone_on_expiries_and_sites_without_a_permit():
    from apps.registry.models import Operator

    _cc(1, operates_flights=False)
    center = _cc(2, operates_flights=True)
    Operator.objects.create(
        full_name="Persona Ficticia",
        employee_id="EMP-534",
        cost_center=center,
        credential_expiry=timezone.localdate() + timedelta(days=5),
    )

    html = (
        login_as("view_aircraft", "view_operator", "view_flightpermission")
        .get(reverse("dashboard"))
        .content.decode()
    )
    panel = html.split('id="upcoming-expirations"')[1].split("</section>")[0]
    rows = panel.split('class="pn-row"')

    for key in ("expiry", "sites_without_permit"):
        row = next(r for r in rows if f'data-attention="{key}"' in r)
        assert 'id-ref--cc cc-s2 cc-chip"' in row, key


def test_without_a_slot_the_pill_carries_no_tone_class():
    html = render_to_string("generic/_id_ref.html", {"kind": "cc", "value": "CC1"})

    assert 'class="id-ref id-ref--cc"' in html


def _contrast():
    path = ROOT / ".claude/skills/diseno-ui/scripts/contrast.py"
    spec = importlib.util.spec_from_file_location("contrast_lv534", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _light(contrast):
    # LV-600: un solo tema.
    return [("claro", contrast.load(CSS_FILES)["claro"])]


@pytest.mark.parametrize("tone", range(1, 11))
def test_each_tone_reads_at_aa_and_its_border_reaches_three_to_one(tone):
    contrast = _contrast()

    for theme, tokens in _light(contrast):
        ink, bg, edge = (f"id-cc{tone}{part}" for part in ("i", "b", "e"))
        # LV-660: texto y borde, sobre blanco y sobre su propio fondo.
        for surface in (bg, "ac-surface"):
            ratio, why = contrast.measure(tokens, ink, surface)
            assert ratio is not None and ratio >= 4.5, (theme, ink, surface, ratio, why)
            ratio, why = contrast.measure(tokens, edge, surface)
            assert ratio is not None and ratio >= 3, (theme, edge, surface, ratio, why)
        # La superficie del tema no es blanca; las tablas y tarjetas sí.
        for name, floor in ((ink, 4.5), (edge, 3)):
            ratio, why = contrast.measure(tokens, name, "ac-surface-raised")
            assert ratio is not None and ratio >= floor, (theme, name, ratio, why)


def test_the_tenth_tone_stays_away_from_the_amber_and_red_of_expiries():
    for part in "ibe":
        value = re.search(rf"--id-cc10{part}: (#[0-9a-fA-F]{{6}})", TECH).group(1)
        hue = colorsys.rgb_to_hsv(*_rgb(value))[0] * 360
        assert 90 <= hue <= 180, (part, value, hue)


def _rgb(value):
    return [int(value[i : i + 2], 16) / 255 for i in (1, 3, 5)]


def _screen():
    layer = TECH[TECH.index("LV-530") :]
    return layer[layer.index("@media screen {") :]


def test_every_slot_has_one_of_ten_tones_in_the_screen_only_layer():
    for tone in range(1, 11):
        rule = re.findall(
            rf"(?m)^  ([^{{}}\n]*?) \{{ --id-cci: var\(--id-cc{tone}i\); "
            rf"--id-ccb: var\(--id-cc{tone}b\); --id-cce: var\(--id-cc{tone}e\); \}}",
            TECH,
        )
        assert len(rule) == 1, tone
        assert rule[0] == f".cc-s{tone}, .cc-s{tone + 10}"
    assert '.id-ref.id-ref--cc[class*="cc-s"] { --id-ref-ink: var(--id-cci);' in TECH
    assert ".cc-s" not in TECH[: TECH.index("@media screen {", TECH.index("LV-530"))]


def test_the_cost_center_pill_has_a_single_shape():
    """LV-660: sin variante hueca, sin cuadrado y sin relleno mezclado."""
    rules = [line for line in _screen().splitlines() if ".id-ref--cc" in line]
    assert rules
    for line in rules:
        if line.lstrip().startswith(".id-ref:not("):
            continue
        assert "transparent" not in line and "::before" not in line, line
    assert "color-mix(" not in TECH


def test_the_pill_without_a_slot_is_a_neutral_fill():
    rule = re.search(r"(?m)^  \.id-ref\.id-ref--cc \{([^}]*)\}", _screen()).group(1)

    assert "background: var(--id-tile);" in rule
    assert "border: 1px solid var(--ac-control-border);" in rule
    contrast = _contrast()
    for _theme, tokens in _light(contrast):
        ratio, why = contrast.measure(tokens, "ac-text", "id-tile")
        assert ratio is not None and ratio >= 4.5, (ratio, why)
