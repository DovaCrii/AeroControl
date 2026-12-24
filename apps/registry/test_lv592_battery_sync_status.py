"""LV-592: la pantalla de baterías dice cuándo se sincronizó y avisa si el feed vino vacío."""

import json

import pytest
from django.core.management import CommandError, call_command
from django.urls import reverse

from apps.core.models import JobRun
from apps.core.testing import login_as

pytestmark = pytest.mark.django_db


def _sync(tmp_path, *batteries, extra=()):
    path = tmp_path / "batteries.json"
    path.write_text(json.dumps({"results": list(batteries)}), encoding="utf-8")
    call_command("sync_batteries", "--from-file", str(path), *extra)


def _page():
    response = login_as("view_battery").get(reverse("battery-list"))
    assert response.status_code == 200
    return response.content.decode()


def test_the_job_summary_says_how_many_came_in_the_feed(tmp_path):
    _sync(tmp_path, {"serial_number": "BAT-1"}, {"serial_number": ""})

    summary = JobRun.objects.get(command="sync_batteries").summary
    assert summary.startswith("feed: 2, 1 created, 0 updated, 1 skipped")


def test_never_synchronized(db):
    assert 'data-last-sync="never"' in _page()


def test_a_normal_run_shows_its_time_without_warning(tmp_path):
    _sync(tmp_path, {"serial_number": "BAT-1"})

    html = _page()

    assert "data-last-sync=" in html and 'data-last-sync="never"' not in html
    assert "data-sync-warning" not in html


def test_an_empty_feed_is_warned_and_a_dry_run_does_not_hide_it(tmp_path):
    _sync(tmp_path)
    _sync(tmp_path, {"serial_number": "BAT-1"}, extra=("--dry-run",))

    assert 'data-sync-warning="empty"' in _page()


def test_a_failed_run_is_warned_without_showing_the_error(tmp_path):
    with pytest.raises(CommandError):
        call_command("sync_batteries", "--from-file", str(tmp_path / "missing.json"))

    html = _page()

    assert 'data-sync-warning="failed"' in html
    assert "missing.json" not in html
