"""LV-521: las dos hojas globales pesan menos que al fijar el plan de rediseño (AC-27)."""

from pathlib import Path

from django.conf import settings

CSS = Path(settings.BASE_DIR) / "static" / "css"
# `app.css` + `identity.css` con salto LF en ac00f6a9 (2026-12-22, `docs/rediseno/`).
WEIGHT_AT_PLAN = 149_582 + 99_876


def test_the_two_global_sheets_weigh_less_than_when_the_plan_was_written():
    total = sum(
        len((CSS / name).read_bytes().replace(b"\r\n", b"\n"))
        for name in ("app.css", "identity.css")
    )
    assert total < WEIGHT_AT_PLAN
