from contextlib import contextmanager
from contextvars import ContextVar

from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.db import models
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

from .managers import UsuarioManager, cambio_bloqueo_autorizado


_cambios_cuenta_autorizados = ContextVar("cambios_cuenta_autorizados", default=False)


@contextmanager
def autorizar_cambios_cuenta():
    token = _cambios_cuenta_autorizados.set(True)
    try:
        yield
    finally:
        _cambios_cuenta_autorizados.reset(token)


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

    puede_activar_desactivar_usuarios = models.BooleanField(
        default=False,
        verbose_name="Puede activar y desactivar usuarios"
    )

    puede_asignar_sucursales = models.BooleanField(
        default=False,
        verbose_name="Puede asignar sucursales a usuarios"
    )

    puede_crear_sucursales = models.BooleanField(
        default=False,
        verbose_name="Puede crear sucursales"
    )

    puede_cambiar_dominio = models.BooleanField(
        default=False,
        verbose_name="Puede cambiar el dominio de la empresa"
    )

    sucursal_actual = models.ForeignKey(
        "businesses.Sucursal",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="usuarios_con_sucursal_actual",
        verbose_name="Última sucursal utilizada",
    )

    intentos_cambio_sucursal = models.PositiveSmallIntegerField(default=0)
    selector_bloqueado = models.BooleanField(
        default=False,
        verbose_name="Selector de sucursales bloqueado",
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
        if self.pk is None and self.empresa_id is not None and any((
            self.puede_editar_datos_usuarios,
            self.puede_crear_usuarios,
            self.puede_activar_desactivar_usuarios,
            self.puede_asignar_sucursales,
            self.puede_crear_sucursales,
            self.puede_cambiar_dominio,
        )):
            raise ValidationError(
                "Los permisos de gestión empresarial solo pueden otorgarse "
                "mediante los servicios autorizados después de crear la cuenta."
            )

        if self.sucursal_actual_id:
            from apps.businesses.models import Sucursal
            sucursal_valida = Sucursal.objects.filter(
                pk=self.sucursal_actual_id,
                empresa_id=self.empresa_id,
            ).exists()
            if not sucursal_valida:
                raise ValidationError(
                    "La última sucursal utilizada debe pertenecer a la empresa del usuario."
                )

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
                .values(
                    "username",
                    "empresa_id",
                    "rol",
                    "is_staff",
                    "is_superuser",
                    "is_active",
                    "puede_editar_datos_usuarios",
                    "puede_crear_usuarios",
                    "puede_activar_desactivar_usuarios",
                    "puede_asignar_sucursales",
                    "puede_crear_sucursales",
                    "puede_cambiar_dominio",
                    "sucursal_actual_id",
                    "intentos_cambio_sucursal",
                    "selector_bloqueado",
                    "intentos_fallidos",
                    "bloqueado_por_intentos",
                )
                .first()
            )

            if original is not None:
                update_fields = kwargs.get("update_fields")
                campos_actualizados = (
                    set(update_fields) if update_fields is not None else None
                )
                if campos_actualizados is not None and "sucursal_actual" in campos_actualizados:
                    campos_actualizados.add("sucursal_actual_id")

                def debe_verificarse(campo):
                    return (
                        campos_actualizados is None
                        or campo in campos_actualizados
                    )

                campos_inmutables = {
                    "username": self.username,
                    "empresa_id": self.empresa_id,
                    "rol": self.rol,
                    "is_staff": self.is_staff,
                    "is_superuser": self.is_superuser,
                }

                if any(
                    debe_verificarse(campo)
                    and original[campo] != valor
                    for campo, valor in campos_inmutables.items()
                ):
                    raise ValidationError(
                        "La identidad, empresa, rol y privilegios de una cuenta "
                        "no pueden modificarse directamente."
                    )

                campos_cuenta = {
                    "is_active": self.is_active,
                    "puede_editar_datos_usuarios": self.puede_editar_datos_usuarios,
                    "puede_crear_usuarios": self.puede_crear_usuarios,
                    "puede_activar_desactivar_usuarios": (
                        self.puede_activar_desactivar_usuarios
                    ),
                    "puede_asignar_sucursales": self.puede_asignar_sucursales,
                    "puede_crear_sucursales": self.puede_crear_sucursales,
                    "puede_cambiar_dominio": self.puede_cambiar_dominio,
                    "sucursal_actual_id": self.sucursal_actual_id,
                }

                if (
                    any(
                        debe_verificarse(campo)
                        and original[campo] != valor
                        for campo, valor in campos_cuenta.items()
                    )
                    and not _cambios_cuenta_autorizados.get()
                ):
                    raise ValidationError(
                        "El estado y los permisos de gestión de cuentas solo "
                        "pueden modificarse mediante servicios autorizados."
                    )

                campos_bloqueo = {
                    "intentos_fallidos": self.intentos_fallidos,
                    "bloqueado_por_intentos": self.bloqueado_por_intentos,
                    "intentos_cambio_sucursal": self.intentos_cambio_sucursal,
                    "selector_bloqueado": self.selector_bloqueado,
                }

                if (
                    any(
                        debe_verificarse(campo)
                        and original[campo] != valor
                        for campo, valor in campos_bloqueo.items()
                    )
                    and not cambio_bloqueo_autorizado()
                ):
                    raise ValidationError(
                        "Los intentos fallidos y el estado de bloqueo solo "
                        "pueden modificarse mediante operaciones autorizadas."
                    )

        return super().save(*args, **kwargs)


    def __str__(self):
        return self.username
