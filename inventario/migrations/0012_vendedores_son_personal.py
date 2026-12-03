import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):
    """Los vendedores dejan de ser una lista aparte: ahora son cuentas de Personal con rol Encargado de ventas.

    Las ventas ya registradas conservan el nombre del vendedor (vendedor_nombre)."""

    dependencies = [
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
        ("inventario", "0011_ventas_mostrador"),
    ]

    operations = [
        migrations.RemoveField(model_name="jornada", name="vendedores"),
        migrations.RemoveField(model_name="ventamostrador", name="vendedor"),
        migrations.DeleteModel(name="Vendedor"),
        migrations.AddField(
            model_name="jornada", name="vendedores",
            field=models.ManyToManyField(blank=True, related_name="jornadas_como_vendedor", to=settings.AUTH_USER_MODEL),
        ),
        migrations.AddField(
            model_name="ventamostrador", name="vendedor",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.SET_NULL,
                                    related_name="ventas_como_vendedor", to=settings.AUTH_USER_MODEL),
        ),
    ]
