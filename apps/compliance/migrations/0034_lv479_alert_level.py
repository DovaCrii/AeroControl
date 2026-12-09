"""LV-479: nivel de la alerta (crítica / informativa) y clasificación de las abiertas.

Agrega `Alert.level` (por defecto `critical`: ante la duda, de más y no de menos) y
clasifica las alertas **abiertas** que ya existen.

Esta migración sólo aplica el corte **grueso**, por lo que cada alerta vigila (con las
tablas históricas, sin importar código vivo que cambiará): sólo el vencimiento del permiso
de vuelo y el seguro de la aeronave pueden ser críticos; todo lo demás (cartas del
mandante y demás documentos, habilitaciones, credenciales, mantenciones, revisiones)
pasa a informativo. El corte fino —el permiso que otro permiso vigente cubre, el aviso
de 45 días que el de 30 ya reemplaza, la aeronave que ni vuela ni está nombrada— depende
de la fecha de hoy y lo hace `reclassify_open_alerts`, que corre cada noche dentro de
`generate_alerts` (o a mano: `manage.py generate_alerts`). Hasta entonces esas pocas
alertas quedan críticas, que es el lado conservador.

Idempotente: sólo escribe las filas cuyo nivel cambia, usa `values_list` (no `.all()`) y
no toca las resueltas. La reversa no hace nada (quitar la columna basta).
"""

from django.db import migrations, models

# (app_label, model, campo vigilado) que pueden ser críticas. Espejo de
# `apps.compliance.alerts.CRITICAL_SUBJECT_FIELDS`, copiado a propósito: una migración no
# debe depender de código que cambiará.
CRITICAL_PAIRS = {
    ("operations", "flightpermission", "valid_until"),
    ("registry", "aircraft", "insurance_expiry"),
}


def classify_open_alerts(apps, schema_editor):
    Alert = apps.get_model("compliance", "Alert")
    rows = Alert.objects.filter(is_resolved=False).values_list(
        "pk",
        "level",
        "content_type__app_label",
        "content_type__model",
        "alert_rule__field_to_watch",
    )
    to_info = []
    to_critical = []
    for pk, level, app_label, model, field in rows:
        wanted = "critical" if (app_label, model, field) in CRITICAL_PAIRS else "info"
        if wanted == level:
            continue
        (to_info if wanted == "info" else to_critical).append(pk)
    if to_info:
        Alert.objects.filter(pk__in=to_info).update(level="info")
    if to_critical:
        Alert.objects.filter(pk__in=to_critical).update(level="critical")


class Migration(migrations.Migration):
    dependencies = [
        ("compliance", "0033_lv469_incident_report_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="alert",
            name="level",
            field=models.CharField(
                choices=[("critical", "Critical"), ("info", "Informational")],
                default="critical",
                max_length=10,
                verbose_name="Level",
            ),
        ),
        migrations.RunPython(classify_open_alerts, migrations.RunPython.noop),
    ]
