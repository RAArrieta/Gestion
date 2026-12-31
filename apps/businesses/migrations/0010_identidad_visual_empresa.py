from django.db import migrations, models
import apps.businesses.branding_validators


class Migration(migrations.Migration):

    dependencies = [
        ("businesses", "0009_permisos_productos_sucursal"),
    ]

    operations = [
        migrations.AddField(
            model_name="empresa",
            name="logo",
            field=models.ImageField(
                blank=True,
                upload_to="empresas/identidad/logos/",
                validators=[apps.businesses.branding_validators.validar_logo_empresa],
                verbose_name="logo de la empresa",
            ),
        ),
        migrations.AddField(
            model_name="empresa",
            name="favicon",
            field=models.ImageField(
                blank=True,
                upload_to="empresas/identidad/favicons/",
                validators=[apps.businesses.branding_validators.validar_favicon_empresa],
                verbose_name="favicon de la empresa",
            ),
        ),
    ]
