from django.db import migrations, models
from django.db.models import Q


class Migration(migrations.Migration):
    dependencies = [("registry", "0046_lv457_aircraft_field_labels")]

    operations = [
        migrations.AddField(
            model_name="costcenter",
            name="color_slot",
            field=models.PositiveSmallIntegerField(
                blank=True, editable=False, null=True
            ),
        ),
        migrations.AddConstraint(
            model_name="costcenter",
            constraint=models.CheckConstraint(
                condition=Q(("color_slot__isnull", True))
                | Q(("color_slot__gte", 1), ("color_slot__lte", 20)),
                name="registry_costcenter_color_slot_range",
            ),
        ),
        migrations.AddConstraint(
            model_name="costcenter",
            constraint=models.UniqueConstraint(
                condition=Q(("color_slot__isnull", False), ("is_active", True)),
                fields=("color_slot",),
                name="registry_costcenter_active_color_slot_uniq",
            ),
        ),
    ]
