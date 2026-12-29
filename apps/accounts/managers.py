from contextlib import contextmanager
from contextvars import ContextVar

from django.contrib.auth.base_user import BaseUserManager
from django.core.exceptions import ValidationError
from django.db import models


_cambios_bloqueo_autorizados = ContextVar(
    "cambios_bloqueo_autorizados", default=False
)


@contextmanager
def autorizar_cambios_bloqueo():
    token = _cambios_bloqueo_autorizados.set(True)
    try:
        yield
    finally:
        _cambios_bloqueo_autorizados.reset(token)


def cambio_bloqueo_autorizado():
    return _cambios_bloqueo_autorizados.get()


class UsuarioQuerySet(models.QuerySet):
    """Bloquea atajos ORM que alteren identidad o privilegios de cuentas."""

    CAMPOS_PROTEGIDOS = {
        "username",
        "empresa",
        "empresa_id",
        "rol",
        "is_staff",
        "is_superuser",
        "password",
        "groups",
        "user_permissions",
        "puede_editar_datos_usuarios",
        "puede_crear_usuarios",
        "debe_cambiar_password",
        "is_active",
        "puede_activar_desactivar_usuarios",
        "puede_asignar_sucursales",
        "sucursal_actual",
        "sucursal_actual_id",
        "intentos_cambio_sucursal",
        "nivel_bloqueo_selector",
        "bloqueo_selector_hasta",
        "selector_bloqueado_permanente",
        "intentos_fallidos",
        "bloqueado_por_intentos",
    }

    def update(self, **kwargs):
        campos_protegidos = self.CAMPOS_PROTEGIDOS.intersection(kwargs)
        campos_bloqueo = {
            "intentos_fallidos", "bloqueado_por_intentos",
            "intentos_cambio_sucursal", "nivel_bloqueo_selector",
            "bloqueo_selector_hasta", "selector_bloqueado_permanente",
        }

        if campos_protegidos and not (
            campos_protegidos.issubset(campos_bloqueo)
            and _cambios_bloqueo_autorizados.get()
        ):
            raise ValidationError(
                "La identidad, los permisos y el bloqueo de usuarios deben "
                "modificarse mediante operaciones autorizadas."
            )
        return super().update(**kwargs)

    def bulk_update(self, objs, fields, batch_size=None):
        if self.CAMPOS_PROTEGIDOS.intersection(fields):
            raise ValidationError(
                "La identidad, los permisos y el bloqueo de usuarios no admiten "
                "modificaciones masivas."
            )
        return super().bulk_update(objs, fields, batch_size=batch_size)

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Los usuarios deben crearse mediante el administrador de usuarios."
        )


class UsuarioManager(BaseUserManager.from_queryset(UsuarioQuerySet)):

    def create_user(self, username, password=None, **extra_fields):

        if not username:
            raise ValueError("El nombre de usuario es obligatorio.")

        usuario = self.model(
            username=username,
            **extra_fields
        )

        usuario.set_password(password)
        usuario.save(using=self._db)

        return usuario

    def create_superuser(self, username, password=None, **extra_fields):

        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)

        if extra_fields.get("is_staff") is not True:
            raise ValueError("El superusuario debe tener is_staff=True.")

        if extra_fields.get("is_superuser") is not True:
            raise ValueError("El superusuario debe tener is_superuser=True.")

        if extra_fields.get("empresa") is not None:
            raise ValueError("El superusuario central no puede pertenecer a una empresa.")

        if extra_fields.get("is_active") is not True:
            raise ValueError("El superusuario debe tener is_active=True.")

        return self.create_user(
            username=username,
            password=password,
            **extra_fields
        )
