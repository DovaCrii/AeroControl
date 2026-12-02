"""Fixtures compartidas de `apps.reporting`."""

import pytest


@pytest.fixture
def manual_section_on(settings):
    """LV-467: enciende la sección 5 (Manual, Act. 19), apagada por defecto en settings.

    Los tests que ejercitan esa sección la piden con esto (o con `pytestmark`), sin
    cambiar lo que miden.
    """
    settings.REPORT_MANUAL_SECTION_ENABLED = True
