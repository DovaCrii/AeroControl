"""Fixtures compartidas de `apps.reporting`."""

import pytest


@pytest.fixture
def manual_section_on(settings):
    """LV-467: enciende la sección 5 (Manual, Act. 19), apagada por defecto en settings.

    Los tests que ejercitan esa sección la piden con esto (o con `pytestmark`), sin
    cambiar lo que miden.
    """
    settings.REPORT_MANUAL_SECTION_ENABLED = True


@pytest.fixture
def example_contact(settings):
    """LV-480: el contacto del membrete **configurado**, para los snapshots congelados.

    Sin configurar no se imprime ningún dato de contacto (ver `test_lv480_contact_footer`).
    Los snapshots de los informes ya emitidos se tomaron con el contacto presente, así que sus
    pruebas lo fijan en vez de regenerarse: el diseño de esas hojas no cambia.
    """
    settings.REPORT_CONTACT_ADDRESS = "Calle Ejemplo 123, Ciudad"
    settings.REPORT_CONTACT_WEB = "www.example.com"
    settings.REPORT_CONTACT_PHONE = "+56 2 0000 0000"
    settings.REPORT_CONTACT_EMAIL = "contacto@example.com"
