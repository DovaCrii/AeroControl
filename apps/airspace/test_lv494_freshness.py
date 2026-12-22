"""LV-494 (AC-01): la vigencia del espacio aéreo distingue «sin cambios» de «nadie consultó».

`fetched_at` sólo se fija al crear una foto nueva, así que reimportar la MISMA fuente no la movía y el
panel la daba por vencida a los 30 días aunque se hubiera comprobado esa mañana. Ahora cada corrida de
`import_airspace_zones` deja un `JobRun`, y el hecho trae `checked_at` (la última comprobación buena) y
`check_failed` (la última falló). KML sintético: la fuente real no va a git (licencia sin confirmar).
"""

import io
from datetime import timedelta
from pathlib import Path

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError
from django.utils import timezone, translation

from apps.airspace import kml_import
from apps.airspace.models import AirspaceSnapshot
from apps.core.jobs import WATCHED_JOBS
from apps.core.models import JobRun, OperationalTenant
from apps.core.testing import login_as
from apps.environment import airspace_near
from apps.environment.summary import airspace_text

KML = Path(__file__).parent / "test_data" / "synthetic_airspace.kml"
COMMAND = "import_airspace_zones"
LONG_AGO = timedelta(days=40)


@pytest.fixture(autouse=True)
def english():
    with translation.override("en"):
        yield


def run(*args):
    call_command(COMMAND, *args, stdout=io.StringIO())


def age_everything(days=LONG_AGO):
    """Hace que la foto y todo lo registrado hasta ahora tengan `days` de antigüedad."""
    then = timezone.now() - days
    AirspaceSnapshot.objects.update(fetched_at=then)
    JobRun.objects.filter(command=COMMAND).update(started_at=then, finished_at=then)


@pytest.fixture
def user(db):
    tenant = OperationalTenant.objects.create(name="Mi empresa", slug="mi-empresa")
    return login_as(
        "view_airspacefeature", "view_flightpermission", member_of=tenant
    ).user


@pytest.fixture
def imported(db):
    run("--file", str(KML))


def date_of(moment):
    return timezone.localtime(moment).strftime("%d-%m")


@pytest.mark.django_db
def test_reimporting_the_same_source_renews_the_check_not_the_photo(imported, user):
    age_everything()
    stored = AirspaceSnapshot.objects.get().fetched_at

    run("--file", str(KML))  # la fuente no cambió

    assert AirspaceSnapshot.objects.count() == 1
    fact = airspace_near.airspace_near_fact(user)
    assert fact["stale"] is False
    assert fact["check_failed"] is False
    assert fact["fetched_at"] == stored  # la foto sigue siendo la de hace 40 días
    assert timezone.localdate(fact["checked_at"]) == timezone.localdate()
    text = airspace_text(fact)
    assert f"unchanged since {date_of(stored)}" in text
    assert f"checked {date_of(fact['checked_at'])}" in text
    assert "more than 30 days" not in text


@pytest.mark.django_db
def test_an_old_photo_nobody_checked_is_still_stale(imported, user):
    age_everything()
    JobRun.objects.filter(command=COMMAND).delete()

    fact = airspace_near.airspace_near_fact(user)

    assert fact["stale"] is True
    assert fact["check_failed"] is False
    assert fact["checked_at"] == fact["fetched_at"]
    assert "unchanged since" not in airspace_text(fact)
    assert "more than 30 days" in airspace_text(fact)


@pytest.mark.django_db
def test_a_dead_source_is_reported_apart_from_a_quiet_one(imported, user, monkeypatch):
    def boom(url, timeout):
        raise kml_import.AirspaceFetchError("The source did not answer (URLError).")

    monkeypatch.setattr(kml_import, "fetch_url", boom)
    with pytest.raises(CommandError):
        run("--url", "https://example.invalid/x.kml")

    assert JobRun.objects.filter(command=COMMAND, result=JobRun.RESULT_ERROR).exists()
    fact = airspace_near.airspace_near_fact(user)
    assert fact["check_failed"] is True
    failed = airspace_text(fact)
    assert "could not be checked" in failed
    assert failed != airspace_text({**fact, "check_failed": False})
    assert failed != airspace_text({"state": "nosnapshot"})


@pytest.mark.django_db
def test_a_good_check_after_the_failure_clears_it(imported, user, monkeypatch):
    monkeypatch.setattr(
        kml_import,
        "fetch_url",
        lambda url, timeout: (_ for _ in ()).throw(
            kml_import.AirspaceFetchError("down")
        ),
    )
    with pytest.raises(CommandError):
        run("--url", "https://example.invalid/x.kml")
    monkeypatch.undo()
    run("--file", str(KML))

    assert airspace_near.airspace_near_fact(user)["check_failed"] is False


@pytest.mark.django_db
def test_a_dry_run_is_not_a_check(imported, user):
    age_everything()
    run("--file", str(KML), "--dry-run")

    assert airspace_near.airspace_near_fact(user)["stale"] is True


@pytest.mark.django_db
def test_without_a_snapshot_nothing_changes(user):
    assert airspace_near.airspace_near_fact(user) == {"state": "nosnapshot"}


def test_the_import_is_watched_by_the_scheduled_jobs_watchdog():
    assert COMMAND in WATCHED_JOBS


@pytest.mark.django_db
def test_the_spanish_text_says_unchanged_and_checked(imported, user):
    age_everything()
    run("--file", str(KML))
    fact = airspace_near.airspace_near_fact(user)
    with translation.override("es"):
        text = airspace_text(fact)
    assert "sin cambios desde el" in text and "comprobada el" in text
