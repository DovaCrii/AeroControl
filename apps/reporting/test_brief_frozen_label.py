"""LV-538: el aviso del Dato Ejecutivo congelado se lee en español.

Las dos plantillas del brief usan `{% blocktranslate %}`, que
`apps/core/test_translations.py` no escanea: la entrada faltaba en el catálogo y
la frase salía en inglés sin que nada fallara. Datos **ficticios** congelados.
"""

import json
from datetime import date
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission, User
from django.urls import reverse

from apps.reporting.models import ReportRun

SNAPSHOTS = Path(__file__).parent / "snapshots"


@pytest.fixture
def reader_client(client, db):
    user = User.objects.create_user("reader", password="x")
    user.user_permissions.add(
        Permission.objects.get(
            codename="view_reportrun", content_type__app_label="reporting"
        )
    )
    client.force_login(user)
    return client


@pytest.mark.django_db
@pytest.mark.parametrize(
    "payload_file, period, template",
    [
        (
            "payload_2026_08.json",
            date(2026, 8, 1),
            "reporting/executive_brief.html",
        ),
        (
            "payload_2026_12_v5.json",
            date(2026, 12, 1),
            "reporting/executive_brief_sheet.html",
        ),
    ],
)
def test_the_frozen_brief_says_it_in_spanish(
    reader_client, payload_file, period, template
):
    payload = json.loads((SNAPSHOTS / payload_file).read_text("utf-8"))
    ReportRun.objects.create(
        period=period, revision=0, generated_by="test", payload=payload
    )

    response = reader_client.get(
        reverse("monthly-report-brief"), {"period": f"{period:%Y-%m}"}
    )

    assert response.status_code == 200
    assert template in [t.name for t in response.templates]
    html = response.content.decode()
    assert "Informe congelado · Revisión 0" in html
    assert "Frozen payload" not in html
