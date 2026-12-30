"""`LV-668`: de cada serie de la aeronave manda un solo documento vigente."""

from datetime import timedelta
from io import StringIO

import pytest
from django.contrib.contenttypes.models import ContentType
from django.core.management import call_command
from django.core.management.base import CommandError
from django.urls import reverse
from django.utils import timezone

from apps.compliance.models import Alert, AlertRule, Document, DocumentType
from apps.compliance.series import pick_current
from apps.core.models import AuditEvent
from apps.core.testing import login_as
from apps.operations.grounding import grounding_reasons, load_documents
from apps.operations.readiness import aircraft_check, check_aircraft_for_assistant
from apps.registry.models import Aircraft

pytestmark = pytest.mark.django_db

REGISTRATION = "aircraft-registration"
INSPECTION = "drone-inspection"
JAC = "jac-insurance-approval"


def today():
    return timezone.localdate()


def days(n):
    return today() + timedelta(days=n)


def doc_type(code):
    return DocumentType.objects.get_or_create(code=code, defaults={"name": code})[0]


@pytest.fixture
def aircraft():
    return Aircraft.objects.create(
        registration="RPA-9668", serial_number="S-9668", insurance_expiry=days(300)
    )


def document(aircraft, code, expiry, *, current=True, active=True, loaded=0, **extra):
    """`loaded`: cuántos días atrás se cargó."""
    row = Document.objects.create(
        content_type=ContentType.objects.get_for_model(Aircraft),
        object_id=aircraft.pk,
        doc_type=doc_type(code),
        title=f"{code} {expiry}",
        file_path="x.pdf",
        issue_date=extra.pop("issued", None),
        expiry_date=expiry,
        is_current_version=current,
        is_active=active,
        **extra,
    )
    if loaded:
        stamp = timezone.now() - timedelta(days=loaded)
        Document.objects.filter(pk=row.pk).update(created_at=stamp)
        row.refresh_from_db()
    return row


def reasons(aircraft):
    docs = load_documents([aircraft.pk])[str(aircraft.pk)]
    return {
        reason.code: reason.since
        for reason in grounding_reasons(
            aircraft,
            today(),
            docs=docs,
            hold=None,
            levels=[],
            registration_required=False,
        )
    }


class TestPickCurrent:
    def test_the_order_is_current_expiry_issue_and_upload(self, aircraft):
        history = document(aircraft, INSPECTION, days(900), current=False)
        short = document(aircraft, INSPECTION, days(10))
        far = document(aircraft, INSPECTION, days(100), loaded=20)
        assert pick_current([history, short, far]) == far
        forever = document(aircraft, INSPECTION, None, loaded=30)
        assert pick_current([history, short, far, forever]) == forever

        older = document(aircraft, JAC, days(50), issued=days(-30))
        newer = document(aircraft, JAC, days(50), issued=days(-5), loaded=9)
        assert pick_current([older, newer]) == newer
        first = document(aircraft, REGISTRATION, days(50), loaded=9)
        last = document(aircraft, REGISTRATION, days(50))
        assert pick_current([last, first]) == last
        assert pick_current([]) is None


class TestExpiredInASeries:
    @pytest.mark.parametrize("code", [JAC, REGISTRATION, INSPECTION])
    def test_a_valid_one_of_the_same_series_silences_the_expired_one(
        self, aircraft, code
    ):
        document(aircraft, code, days(-10))
        document(aircraft, code, days(90))
        assert "document_expired" not in reasons(aircraft)

    def test_one_without_expiry_and_one_expiring_today_are_still_in_force(
        self, aircraft
    ):
        document(aircraft, REGISTRATION, days(-10))
        document(aircraft, REGISTRATION, None)
        document(aircraft, INSPECTION, days(-10))
        document(aircraft, INSPECTION, today())
        assert "document_expired" not in reasons(aircraft)

    def test_another_series_does_not_silence_it(self, aircraft):
        document(aircraft, INSPECTION, days(-10))
        document(aircraft, REGISTRATION, days(90))
        assert reasons(aircraft)["document_expired"] == days(-10)

    def test_other_types_do_not_change(self, aircraft):
        document(aircraft, "airworthiness", days(-10))
        document(aircraft, "airworthiness", days(90))
        assert reasons(aircraft)["document_expired"] == days(-10)

    def test_all_expired_still_grounds(self, aircraft):
        document(aircraft, INSPECTION, days(-30))
        document(aircraft, INSPECTION, days(-10))
        assert reasons(aircraft)["document_expired"] == days(-30)


class TestCanItFly:
    def test_the_screen_ignores_the_renewed_one_but_not_the_rest(self, aircraft):
        old = document(aircraft, JAC, days(-10))
        document(aircraft, JAC, days(200))
        other = document(aircraft, "airworthiness", days(-5))
        document(aircraft, "airworthiness", days(200))

        labels = [f.label for f in aircraft_check(aircraft, today()).blockers]

        assert old.title not in labels
        assert other.title in labels

    def test_the_assistant_reads_the_same_rule(self, aircraft):
        document(aircraft, JAC, days(-10))
        document(aircraft, JAC, days(200))
        document(aircraft, INSPECTION, days(-3))

        found = check_aircraft_for_assistant(aircraft, today())

        expired = {
            (entry["item"], entry["date"])
            for entry in found["blockers"]
            if entry["flag"] == "expired"
        }
        assert expired == {(INSPECTION, days(-3).isoformat())}


class TestAtTheCutoff:
    def at(self, aircraft, cutoff):
        return load_documents([aircraft.pk], at=cutoff)[str(aircraft.pk)]

    def test_a_series_takes_the_farthest_one_not_the_last_uploaded(self, aircraft):
        far = document(aircraft, JAC, days(200), loaded=40)
        document(aircraft, JAC, days(20), loaded=30)
        assert self.at(aircraft, days(-1)) == [far]

    def test_what_was_uploaded_after_the_cutoff_does_not_count(self, aircraft):
        old = document(aircraft, INSPECTION, days(20), loaded=40)
        document(aircraft, INSPECTION, days(400))
        assert self.at(aircraft, days(-10)) == [old]

    def test_other_types_keep_the_last_uploaded(self, aircraft):
        document(aircraft, "airworthiness", days(200), loaded=40)
        last = document(aircraft, "airworthiness", days(20), loaded=30)
        assert self.at(aircraft, days(-1)) == [last]


def test_the_versions_are_of_the_same_type_and_not_archived(aircraft):
    current = document(aircraft, INSPECTION, days(90))
    previous = document(aircraft, INSPECTION, days(-10), current=False)
    document(aircraft, INSPECTION, days(-20), current=False, active=False)
    document(aircraft, REGISTRATION, days(-10), current=False)

    response = login_as("view_document").get(
        reverse("document-detail", args=[current.pk])
    )

    assert list(response.context["versions"]) == [previous]


def run(*args):
    out = StringIO()
    call_command("reconcile_document_series", *args, stdout=out)
    return out.getvalue()


@pytest.fixture
def duplicated(aircraft):
    old = document(aircraft, INSPECTION, days(20))
    new = document(aircraft, INSPECTION, days(200))
    jac = [document(aircraft, JAC, days(20)), document(aircraft, JAC, days(200))]
    other = [
        document(aircraft, "airworthiness", days(20)),
        document(aircraft, "airworthiness", days(200)),
    ]
    rule = AlertRule.objects.create(
        name="Documents",
        entity_type="compliance.Document",
        field_to_watch="expiry_date",
    )
    alert = Alert.objects.create(
        alert_rule=rule,
        content_type=ContentType.objects.get_for_model(Document),
        object_id=old.pk,
        message="expiring",
    )
    return {"old": old, "new": new, "jac": jac, "other": other, "alert": alert}


def current_pks():
    return set(
        Document.objects.filter(is_current_version=True).values_list("pk", flat=True)
    )


class TestReconcileCommand:
    def test_by_default_it_only_says_what_it_would_do(self, duplicated):
        before = current_pks()

        out = run()

        assert "Would mark 1 document(s)" in out
        assert str(duplicated["old"].pk) in out
        assert current_pks() == before
        duplicated["alert"].refresh_from_db()
        assert not duplicated["alert"].is_resolved
        assert not AuditEvent.objects.filter(action="document_series_reconciled")

    def test_apply_retires_the_older_one_and_leaves_jac_alone(self, duplicated):
        before = current_pks()

        out = run("--apply")

        assert current_pks() == before - {duplicated["old"].pk}
        duplicated["alert"].refresh_from_db()
        assert duplicated["alert"].is_resolved
        event = AuditEvent.objects.get(action="document_series_reconciled")
        assert event.object_id == str(duplicated["old"].pk)
        assert event.metadata["kept_document_id"] == str(duplicated["new"].pk)
        assert "REVIEW BY HAND RPA-9668" in out
        assert all(str(row.pk) in out for row in duplicated["jac"])
        assert "Marked 0 document(s)" in run("--apply")

    def test_without_the_series_types_it_fails(self):
        DocumentType.objects.filter(code__in=[JAC, REGISTRATION, INSPECTION]).delete()

        with pytest.raises(CommandError, match="seed_document_types"):
            run("--apply")
