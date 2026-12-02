"""LV-469: el tipo «Informe de incidente» y la aclaración de la investigación.

El PDF que se sube a un centro de costo tras un incidente con daño a la propiedad
es el **informe** del hecho (preliminar: antecedentes, secuencia, declaración y
consecuencias), no su investigación. El catálogo sólo ofrecía
`incident-investigation-record`, así que el informe se subía con un tipo equivocado.

- Crea `incident-report` («Informe de incidente»), operacional, sin vencimiento,
  `sort_order` 30: justo antes de la investigación (40).
- Aclara la `description` de `incident-investigation-record` SIN tocar su `code`
  ni su nombre. Sólo cambia si sigue valiendo el texto anterior (uno editado a
  mano se deja).

`seed_document_types` no se corre al desplegar, por eso esto es migración.
Idempotente por `code`; la reversa restaura el texto anterior y borra el tipo
nuevo sólo si nadie lo usó (`Document.doc_type` es PROTECT).
"""

from django.db import migrations

NEW_CODE = "incident-report"
NEW_TYPE = {
    "name": "Informe de incidente",
    "description": "Reporte inicial del hecho: qué pasó, daños y declaración",
    "category": "operational",
    "sort_order": 30,
    "requires_expiry": False,
    "is_insurance": False,
    "is_operational_record": False,
}

INVESTIGATION_CODE = "incident-investigation-record"
INVESTIGATION_DESCRIPTION = (
    "Análisis de un incidente y de sus causas",
    "Análisis formal de causas y acciones de un incidente (investigación "
    "posterior al informe)",
)


def apply_report_type(apps, schema_editor):
    DocumentType = apps.get_model("compliance", "DocumentType")
    if not DocumentType.objects.filter(code=NEW_CODE).values_list("pk").exists():
        DocumentType.objects.create(code=NEW_CODE, **NEW_TYPE)
    DocumentType.objects.filter(
        code=INVESTIGATION_CODE, description=INVESTIGATION_DESCRIPTION[0]
    ).update(description=INVESTIGATION_DESCRIPTION[1])


def revert_report_type(apps, schema_editor):
    DocumentType = apps.get_model("compliance", "DocumentType")
    Document = apps.get_model("compliance", "Document")
    DocumentType.objects.filter(
        code=INVESTIGATION_CODE, description=INVESTIGATION_DESCRIPTION[1]
    ).update(description=INVESTIGATION_DESCRIPTION[0])
    kind = DocumentType.objects.filter(code=NEW_CODE).first()
    if kind is not None and not Document.objects.filter(doc_type=kind).exists():
        kind.delete()


class Migration(migrations.Migration):
    dependencies = [("compliance", "0032_lv461_incident_facts")]

    operations = [migrations.RunPython(apply_report_type, revert_report_type)]
