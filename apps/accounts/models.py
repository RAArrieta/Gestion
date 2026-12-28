from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .managers import UsuarioManager


class Usuario(AbstractUser):
    objects = UsuarioManager()

    username = models.CharField(
        _("username"),
        max_length=150,
        unique=False,
        help_text=_(
            "Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only."
        ),
        validators=[UnicodeUsernameValidator()],
        error_messages={
            "unique": _("A user with that username already exists."),
        },
    )

    class Rol(models.TextChoices):
        PROPIETARIO = "propietario", "Propietario"
        ADMINISTRADOR = "administrador", "Administrador"
        EMPLEADO = "empleado", "Empleado"

    empresa = models.ForeignKey(
        "businesses.Empresa",
        on_delete=models.PROTECT,
        related_name="usuarios",
        null=True,
        blank=True
    )

    rol = models.CharField(
        max_length=20,
        choices=Rol.choices,
        default=Rol.EMPLEADO
    )

    intentos_fallidos = models.PositiveSmallIntegerField(
        default=0,
        verbose_name="Intentos fallidos"
    )

    bloqueado_por_intentos = models.BooleanField(
        default=False,
        verbose_name="Bloqueado por intentos fallidos"
    )

    puede_editar_datos_usuarios = models.BooleanField(
        default=False,
        verbose_name="Puede editar datos de usuarios"
    )

    puede_crear_usuarios = models.BooleanField(
        default=False,
        verbose_name="Puede crear usuarios"
    )

    debe_cambiar_password = models.BooleanField(
        default=False,
        verbose_name="Debe cambiar contraseña"
    )

    sesion_activa = models.CharField(
        max_length=40,
        null=True,
        blank=True,
        verbose_name="Clave de sesión activa"
    )

    class Meta:
        verbose_name = "Usuario"
        verbose_name_plural = "Usuarios"

        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "username"],
                name="usuario_nombre_unico_por_empresa"
            ),
            models.UniqueConstraint(
                fields=["username"],
                condition=Q(empresa__isnull=True),
                name="usuario_nombre_unico_central"
            ),
        ]

    def save(self, *args, **kwargs):
        if self.empresa_id is not None and (self.is_staff or self.is_superuser):
            raise ValidationError(
                "Los usuarios empresariales no pueden tener privilegios de administración central."
            )

        if self.is_superuser and not self.is_staff:
            raise ValidationError(
                "Un superusuario debe tener is_staff=True."
            )

        if self.pk:
            original = (
                type(self)._base_manager
                .filter(pk=self.pk)
                .values("username", "empresa_id", "rol", "is_staff", "is_superuser")
                .first()
            )
            if original is not None:
                campos_inmutables = {
                    "username": self.username,
                    "empresa_id": self.empresa_id,
                    "rol": self.rol,
                    "is_staff": self.is_staff,
                    "is_superuser": self.is_superuser,
                }
                if any(original[campo] != valor for campo, valor in campos_inmutables.items()):
                    raise ValidationError(
                        "La identidad, empresa, rol y privilegios de una cuenta "
                        "no pueden modificarse directamente."
                    )

        return super().save(*args, **kwargs)

    def __str__(self):
        return self.username
