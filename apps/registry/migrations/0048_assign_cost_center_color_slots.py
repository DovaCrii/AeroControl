"""LV-534: casilla de color para los centros de costo activos, por antigüedad."""

from django.db import migrations

SLOTS = 20


def assign(apps, schema_editor):
    manager = apps.get_model("registry", "CostCenter").objects.using(
        schema_editor.connection.alias
    )
    taken = set(
        manager.filter(is_active=True, color_slot__isnull=False).values_list(
            "color_slot", flat=True
        )
    )
    free = [n for n in range(1, SLOTS + 1) if n not in taken]
    pending = manager.filter(is_active=True, color_slot__isnull=True).order_by(
        "created_at", "code"
    )
    for pk, slot in zip(pending.values_list("pk", flat=True), free):
        manager.filter(pk=pk).update(color_slot=slot)


def clear(apps, schema_editor):
    apps.get_model("registry", "CostCenter").objects.using(
        schema_editor.connection.alias
    ).update(color_slot=None)


class Migration(migrations.Migration):
    dependencies = [("registry", "0047_costcenter_color_slot")]

    operations = [migrations.RunPython(assign, clear)]
