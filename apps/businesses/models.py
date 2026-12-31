from .guards import (
    cambio_estado_autorizado,
    registro_cambio_dominio_autorizado,
    registro_cambio_estado_autorizado,
    registro_empresa_autorizado,
    registro_sucursal_autorizado,
    registro_dominio_autorizado,
)

import re

from django.core.exceptions import ValidationError
from django.core.validators import RegexValidator
from django.db import models
from django.conf import settings

from django.contrib.auth import get_user_model

from .branding_validators import validar_favicon_empresa, validar_logo_empresa


def validar_cuit(valor):
    """Valida el formato y el dígito verificador de un CUIT."""

    if valor is None or valor == "":
        return

    if not re.fullmatch(r"\d{11}", valor):
        raise ValidationError(
            "El CUIT debe contener exactamente 11 dígitos."
        )

    numeros = [int(digito) for digito in valor]
    multiplicadores = [5, 4, 3, 2, 7, 6, 5, 4, 3, 2]

    suma = sum(
        numero * multiplicador
        for numero, multiplicador in zip(
            numeros[:10], multiplicadores
        )
    )

    resultado = 11 - (suma % 11)

    if resultado == 11:
        resultado = 0
    elif resultado == 10:
        resultado = 9

    if resultado != numeros[10]:
        raise ValidationError("El CUIT ingresado no es válido.")


class NoEliminarQuerySet(models.QuerySet):

    def delete(self):
        raise ValidationError(
            "No se permite eliminar registros de forma permanente."
        )

    def update(self, **kwargs):
        raise ValidationError(
            "Las empresas y sucursales deben modificarse mediante sus servicios autorizados."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Las empresas y sucursales deben modificarse mediante sus servicios autorizados."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Los registros deben crearse mediante los servicios autorizados."
        )



class Empresa(models.Model):

    objects = NoEliminarQuerySet.as_manager()

    nombre = models.CharField(max_length=150)
    razon_social = models.CharField(max_length=200, blank=True)
    cuit = models.CharField(
        max_length=11,
        blank=True,
        null=True,
        unique=True,
        validators=[validar_cuit]
    )

    nombre_contacto = models.CharField(max_length=150)
    email_contacto = models.EmailField()
    telefono_contacto = models.CharField(max_length=30)

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    activa = models.BooleanField(default=False)
    logo = models.ImageField(
        upload_to="empresas/identidad/logos/",
        blank=True,
        validators=[validar_logo_empresa],
        verbose_name="logo de la empresa",
    )
    favicon = models.ImageField(
        upload_to="empresas/identidad/favicons/",
        blank=True,
        validators=[validar_favicon_empresa],
        verbose_name="favicon de la empresa",
    )

    class Meta:
        verbose_name = "Empresa"
        verbose_name_plural = "Empresas"
        ordering = ["nombre"]

    def save(self, *args, **kwargs):
        if self.pk is None:
            if not registro_empresa_autorizado():
                raise ValidationError(
                    "Las empresas deben registrarse mediante el servicio autorizado."
                )
            self.activa = False

        if self.pk:
            estado_original = (
                type(self).objects
                .filter(pk=self.pk)
                .values_list("activa", flat=True)
                .first()
            )

            if (
                estado_original is not None
                and estado_original != self.activa
                and not cambio_estado_autorizado()
            ):
                raise ValidationError(
                    "El estado de la empresa solo puede modificarse "
                    "mediante los servicios autorizados."
                )

        if self.cuit:
            self.cuit = re.sub(r"[\s-]", "", self.cuit)
        else:
            self.cuit = None

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "No se permite eliminar empresas permanentemente."
        )

    def __str__(self):
        return self.nombre



class DominioEmpresaQuerySet(models.QuerySet):

    def delete(self):
        raise ValidationError(
            "No se permite eliminar dominios registrados."
        )

    def update(self, **kwargs):
        raise ValidationError(
            "Los dominios deben modificarse mediante los servicios autorizados."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Los dominios deben modificarse mediante los servicios autorizados."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Los dominios deben crearse mediante los servicios autorizados."
        )


class DominioEmpresa(models.Model):

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name="dominios"
    )

    subdominio = models.CharField(
        max_length=63,
        unique=True,
        validators=[
            RegexValidator(
                regex=r"^[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?$",
                message=(
                    "El subdominio debe contener solamente letras "
                    "minúsculas, números y guiones. No puede comenzar "
                    "ni terminar con un guion."
                )
            )
        ]
    )

    vigente = models.BooleanField(default=True)

    objects = DominioEmpresaQuerySet.as_manager()

    class Meta:
        verbose_name = "Dominio de empresa"
        verbose_name_plural = "Dominios de empresas"

        constraints = [
            models.UniqueConstraint(
                fields=["empresa"],
                condition=models.Q(vigente=True),
                name="empresa_un_solo_dominio_vigente"
            )
        ]

    def save(self, *args, **kwargs):
        if self.pk is None and not registro_dominio_autorizado():
            raise ValidationError(
                "Los dominios deben crearse mediante los servicios autorizados."
            )

        if self.pk:
            original = type(self).objects.get(pk=self.pk)

            if (
                original.empresa_id != self.empresa_id
                or original.subdominio != self.subdominio
            ):
                raise ValidationError(
                    "No se puede cambiar la empresa ni el subdominio "
                    "de un dominio registrado."
                )

            if (
                original.vigente != self.vigente
                and not cambio_estado_autorizado()
            ):
                raise ValidationError(
                    "La vigencia de un dominio solamente puede "
                    "modificarse mediante los servicios autorizados."
                )

        self.subdominio = self.subdominio.lower()
        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Los dominios registrados no pueden eliminarse."
        )

    def __str__(self):
        return f"{self.subdominio}.gestia.com"


class Sucursal(models.Model):

    objects = NoEliminarQuerySet.as_manager()

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name="sucursales"
    )

    nombre = models.CharField(max_length=150)
    direccion = models.CharField(max_length=250, blank=True)
    telefono = models.CharField(max_length=30, blank=True)
    email = models.EmailField(blank=True)

    fecha_creacion = models.DateTimeField(auto_now_add=True)
    activa = models.BooleanField(default=False)

    class Meta:
        verbose_name = "Sucursal"
        verbose_name_plural = "Sucursales"
        ordering = ["nombre"]

        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "nombre"],
                name="sucursal_nombre_unico_por_empresa"
            )
        ]

    def clean(self):
        if not self.pk and self.empresa_id and not self.empresa.activa:
            if self.empresa.sucursales.exists():
                raise ValidationError(
                    "No se pueden crear sucursales en una empresa inactiva."
                )

    def save(self, *args, **kwargs):
        if self.pk is None:
            if not registro_sucursal_autorizado():
                raise ValidationError(
                    "Las sucursales deben crearse mediante los servicios autorizados."
                )
            self.activa = False

        if self.pk:
            empresa_original = (
                type(self).objects
                .filter(pk=self.pk)
                .values_list("empresa_id", flat=True)
                .first()
            )

            if (
                empresa_original is not None
                and empresa_original != self.empresa_id
            ):
                raise ValidationError(
                    "No se puede cambiar la empresa de una sucursal registrada."
                )

            estado_original = (
                type(self).objects
                .filter(pk=self.pk)
                .values_list("activa", flat=True)
                .first()
            )

            if (
                estado_original is not None
                and estado_original != self.activa
                and not cambio_estado_autorizado()
            ):
                raise ValidationError(
                    "El estado de la sucursal solo puede modificarse "
                    "mediante los servicios autorizados."
                )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "No se permite eliminar sucursales permanentemente."
        )

    def __str__(self):
        return f"{self.empresa.nombre} - {self.nombre}"


class RegistroCambioEstadoQuerySet(models.QuerySet):
    """
    Impide modificar o eliminar registros de auditoría mediante
    las operaciones habituales del ORM.
    """

    def update(self, **kwargs):
        raise ValidationError(
            "Los registros de auditoría no pueden modificarse."
        )

    def delete(self):
        raise ValidationError(
            "Los registros de auditoría no pueden eliminarse."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Los registros de auditoría solo pueden crearse "
            "mediante los servicios autorizados."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Los registros de auditoría no pueden modificarse."
        )

class RegistroCambioEstado(models.Model):
    """
    Historial de activaciones y desactivaciones de empresas
    y sucursales.
    """

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name="registros_auditoria",
        verbose_name="empresa",
    )

    sucursal = models.ForeignKey(
        Sucursal,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="registros_auditoria",
        verbose_name="sucursal",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cambios_estado_gestia",
        verbose_name="usuario responsable",
    )

    estado_anterior = models.BooleanField(
        verbose_name="estado anterior",
    )

    estado_nuevo = models.BooleanField(
        verbose_name="estado nuevo",
    )

    fecha_hora = models.DateTimeField(
        auto_now_add=True,
        verbose_name="fecha y hora",
    )

    objects = RegistroCambioEstadoQuerySet.as_manager()

    class Meta:
        verbose_name = "registro de cambio de estado"
        verbose_name_plural = "registros de cambios de estado"
        ordering = ["-fecha_hora"]

    def clean(self):
        super().clean()

        if self.sucursal and self.sucursal.empresa_id != self.empresa_id:
            raise ValidationError(
                "La sucursal indicada no pertenece a la empresa seleccionada."
            )

        if self.estado_anterior == self.estado_nuevo:
            raise ValidationError(
                "El estado anterior y el nuevo no pueden ser iguales."
            )

        if self.sucursal_id:
            estado_actual = Sucursal.objects.values_list(
                "activa",
                flat=True,
            ).get(pk=self.sucursal_id)
        else:
            estado_actual = Empresa.objects.values_list(
                "activa",
                flat=True,
            ).get(pk=self.empresa_id)

        if self.actor_id:
            actor_valido = get_user_model().objects.filter(
                pk=self.actor_id,
                is_active=True,
                is_staff=True,
                is_superuser=True,
                empresa__isnull=True,
            ).exists()

            if not actor_valido:
                raise ValidationError(
                    "El responsable de la auditoría debe ser un "
                    "administrador central activo de Gestia."
                )

        if self.estado_nuevo != estado_actual:
            raise ValidationError(
                "El nuevo estado registrado no coincide con el estado actual."
            )

    def save(self, *args, **kwargs):
        if not registro_cambio_estado_autorizado():
            raise ValidationError(
                "Los registros de auditoría solo pueden crearse "
                "mediante los servicios autorizados."
            )

        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Los registros de auditoría no pueden modificarse."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Los registros de auditoría no pueden eliminarse."
        )

    def __str__(self):
        objeto = (
            f"{self.empresa.nombre} - {self.sucursal.nombre}"
            if self.sucursal
            else self.empresa.nombre
        )
        accion = "activación" if self.estado_nuevo else "desactivación"

        return f"{objeto} - {accion} - {self.fecha_hora}"

class RegistroCambioDominioQuerySet(models.QuerySet):
    """
    Impide modificar o eliminar registros de auditoría
    mediante las operaciones habituales del ORM.
    """
    def update(self, **kwargs):
        raise ValidationError(
            "Los registros de auditoría de dominios no pueden modificarse."
        )

    def delete(self):
        raise ValidationError(
            "Los registros de auditoría de dominios no pueden eliminarse."
        )

    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError(
            "Los registros de auditoría de dominios "
            "solo pueden crearse mediante el servicio autorizado."
        )

    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError(
            "Los registros de auditoría de dominios no pueden modificarse."
        )


class RegistroCambioDominio(models.Model):
    """
    Historial de cambios de subdominio de una empresa.
    """

    empresa = models.ForeignKey(
        Empresa,
        on_delete=models.PROTECT,
        related_name="registros_cambio_dominio",
        verbose_name="empresa",
    )

    dominio_anterior = models.ForeignKey(
        DominioEmpresa,
        on_delete=models.PROTECT,
        related_name="cambios_como_dominio_anterior",
        verbose_name="dominio anterior",
    )

    dominio_nuevo = models.ForeignKey(
        DominioEmpresa,
        on_delete=models.PROTECT,
        related_name="cambios_como_dominio_nuevo",
        verbose_name="dominio nuevo",
    )

    subdominio_anterior = models.CharField(
        max_length=63,
        verbose_name="subdominio anterior",
    )

    subdominio_nuevo = models.CharField(
        max_length=63,
        verbose_name="subdominio nuevo",
    )

    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cambios_dominio_gestia",
        verbose_name="usuario responsable",
    )

    fecha_hora = models.DateTimeField(
        auto_now_add=True,
        verbose_name="fecha y hora",
    )

    objects = RegistroCambioDominioQuerySet.as_manager()

    class Meta:
        verbose_name = "registro de cambio de dominio"
        verbose_name_plural = "registros de cambios de dominio"
        ordering = ["-fecha_hora"]

    def clean(self):
        super().clean()

        if self.dominio_anterior_id and self.dominio_nuevo_id:

            if self.dominio_anterior_id == self.dominio_nuevo_id:
                raise ValidationError(
                    "El dominio anterior y el nuevo deben ser diferentes."
                )

            if (
                self.dominio_anterior.empresa_id != self.empresa_id
                or self.dominio_nuevo.empresa_id != self.empresa_id
            ):
                raise ValidationError(
                    "Ambos dominios deben pertenecer a la empresa indicada."
                )

            if (
                self.subdominio_anterior != self.dominio_anterior.subdominio
                or self.subdominio_nuevo != self.dominio_nuevo.subdominio
            ):
                raise ValidationError(
                    "Los subdominios registrados no coinciden "
                    "con sus respectivos dominios."
                )
        if self.actor_id:
            actor_valido = get_user_model().objects.filter(
                pk=self.actor_id,
                empresa_id=self.empresa_id,
                is_active=True,
                rol__in=[
                    get_user_model().Rol.PROPIETARIO,
                    get_user_model().Rol.ADMINISTRADOR,
                ],
            ).exists()

            if not actor_valido:
                raise ValidationError(
                    "El responsable de la auditoría debe ser un "
                    "Propietario o Administrador activo de la empresa."
                )

        if self.subdominio_anterior == self.subdominio_nuevo:
            raise ValidationError(
                "El subdominio anterior y el nuevo deben ser diferentes."
            )

    def save(self, *args, **kwargs):
        if not registro_cambio_dominio_autorizado():
            raise ValidationError(
                "Los registros de cambio de dominio solo pueden "
                "crearse mediante el servicio autorizado."
            )

        if self.pk and type(self).objects.filter(pk=self.pk).exists():
            raise ValidationError(
                "Los registros de auditoría no pueden modificarse."
            )

        self.full_clean()
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError(
            "Los registros de auditoría no pueden eliminarse."
        )

    def __str__(self):
        return (
            f"{self.empresa.nombre} - "
            f"{self.subdominio_anterior} → "
            f"{self.subdominio_nuevo} - "
            f"{self.fecha_hora}"
        )

class AsignacionSucursalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Las asignaciones deben modificarse mediante servicios autorizados.")
    def delete(self):
        raise ValidationError("Las asignaciones no pueden eliminarse permanentemente.")
    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError("Las asignaciones deben crearse mediante servicios autorizados.")
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Las asignaciones deben modificarse mediante servicios autorizados.")


class AsignacionSucursal(models.Model):
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="asignaciones_sucursal")
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="asignaciones_usuario")
    activa = models.BooleanField(default=True)
    creado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="asignaciones_sucursal_creadas")
    fecha_creacion = models.DateTimeField(auto_now_add=True)
    objects = AsignacionSucursalQuerySet.as_manager()

    class Meta:
        verbose_name = "asignación de sucursal"
        verbose_name_plural = "asignaciones de sucursales"
        constraints = [models.UniqueConstraint(fields=["usuario", "sucursal"], name="usuario_sucursal_unica")]
        ordering = ["sucursal__nombre"]

    def clean(self):
        super().clean()
        if self.usuario_id and self.sucursal_id:
            if self.usuario.empresa_id is None or self.usuario.empresa_id != self.sucursal.empresa_id:
                raise ValidationError("El usuario y la sucursal deben pertenecer a la misma empresa.")
        if self.creado_por_id and self.usuario_id and self.creado_por.empresa_id != self.usuario.empresa_id:
            raise ValidationError("Quien registra la asignación debe pertenecer a la misma empresa.")

    def save(self, *args, **kwargs):
        from .assignment_guards import asignacion_sucursal_autorizada, cambio_asignacion_sucursal_autorizado
        if self.pk is None and not asignacion_sucursal_autorizada():
            raise ValidationError("Las asignaciones solo pueden crearse mediante servicios autorizados.")
        if self.pk:
            original = type(self)._base_manager.filter(pk=self.pk).values(
                "usuario_id", "sucursal_id", "creado_por_id", "activa", "fecha_creacion"
            ).first()
            if original is None:
                if not asignacion_sucursal_autorizada():
                    raise ValidationError("Las asignaciones solo pueden crearse mediante servicios autorizados.")
            else:
                if (
                    original["usuario_id"] != self.usuario_id
                    or original["sucursal_id"] != self.sucursal_id
                    or original["creado_por_id"] != self.creado_por_id
                    or original["fecha_creacion"] != self.fecha_creacion
                ):
                    raise ValidationError("No se puede modificar la identidad ni la fecha de creación de una asignación.")
                if original["activa"] != self.activa and not cambio_asignacion_sucursal_autorizado():
                    raise ValidationError("El estado de una asignación solo puede cambiarse mediante servicios autorizados.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Las asignaciones no pueden eliminarse permanentemente.")

    def __str__(self):
        return f"{self.usuario} - {self.sucursal}"


class RegistroCambioAsignacionSucursalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El historial de asignaciones no puede modificarse.")
    def delete(self):
        raise ValidationError("El historial de asignaciones no puede eliminarse.")
    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError("El historial solo puede crearse mediante servicios autorizados.")
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("El historial de asignaciones no puede modificarse.")


class RegistroCambioAsignacionSucursal(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="cambios_asignacion_sucursal")
    asignacion = models.ForeignKey(AsignacionSucursal, on_delete=models.PROTECT, related_name="historial")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cambios_asignacion_recibidos")
    sucursal = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="cambios_asignacion")
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cambios_asignacion_realizados")
    estado_anterior = models.BooleanField(null=True, blank=True)
    estado_nuevo = models.BooleanField()
    fecha_hora = models.DateTimeField(auto_now_add=True)
    objects = RegistroCambioAsignacionSucursalQuerySet.as_manager()

    class Meta:
        verbose_name = "registro de cambio de asignación"
        verbose_name_plural = "registros de cambios de asignaciones"
        ordering = ["-fecha_hora"]

    def clean(self):
        super().clean()
        if self.asignacion_id and (
            self.asignacion.usuario_id != self.usuario_id or self.asignacion.sucursal_id != self.sucursal_id
        ):
            raise ValidationError("El historial no coincide con la asignación indicada.")
        if self.usuario_id and self.sucursal_id:
            if self.usuario.empresa_id != self.empresa_id or self.sucursal.empresa_id != self.empresa_id:
                raise ValidationError("Todos los elementos deben pertenecer a la misma empresa.")
        if self.actor_id:
            actor_valido = get_user_model().objects.filter(
                pk=self.actor_id, empresa_id=self.empresa_id, is_active=True,
                rol__in=[get_user_model().Rol.PROPIETARIO, get_user_model().Rol.ADMINISTRADOR],
            ).exists()
            if not actor_valido:
                raise ValidationError("El responsable debe ser un Propietario o Administrador activo de la empresa.")

    def save(self, *args, **kwargs):
        from .assignment_guards import registro_asignacion_sucursal_autorizado
        if not registro_asignacion_sucursal_autorizado():
            raise ValidationError("El historial solo puede crearse mediante servicios autorizados.")
        if self.pk and type(self)._base_manager.filter(pk=self.pk).exists():
            raise ValidationError("El historial de asignaciones es inmutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("El historial de asignaciones no puede eliminarse.")


class RegistroCambioSucursalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El historial de cambios de sucursal no puede modificarse.")
    def delete(self):
        raise ValidationError("El historial de cambios de sucursal no puede eliminarse.")
    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError("El historial solo puede registrarse mediante servicios autorizados.")
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("El historial de cambios de sucursal no puede modificarse.")


class RegistroCambioSucursal(models.Model):
    empresa = models.ForeignKey(Empresa, on_delete=models.PROTECT, related_name="cambios_sucursal_usuario")
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="cambios_sucursal_usuario")
    sucursal_anterior = models.ForeignKey(Sucursal, on_delete=models.PROTECT, null=True, blank=True, related_name="cambios_como_sucursal_anterior")
    sucursal_nueva = models.ForeignKey(Sucursal, on_delete=models.PROTECT, related_name="cambios_como_sucursal_nueva")
    fecha_hora = models.DateTimeField(auto_now_add=True)
    objects = RegistroCambioSucursalQuerySet.as_manager()

    class Meta:
        verbose_name = "registro de cambio de sucursal"
        verbose_name_plural = "registros de cambios de sucursal"
        ordering = ["-fecha_hora"]

    def clean(self):
        super().clean()
        if self.usuario_id and self.usuario.empresa_id != self.empresa_id:
            raise ValidationError("El usuario debe pertenecer a la empresa registrada.")
        if self.sucursal_nueva_id and self.sucursal_nueva.empresa_id != self.empresa_id:
            raise ValidationError("La sucursal nueva debe pertenecer a la empresa registrada.")
        if self.sucursal_anterior_id and self.sucursal_anterior.empresa_id != self.empresa_id:
            raise ValidationError("La sucursal anterior debe pertenecer a la empresa registrada.")

    def save(self, *args, **kwargs):
        from .assignment_guards import cambio_selector_sucursal_autorizado
        if not cambio_selector_sucursal_autorizado():
            raise ValidationError("El historial solo puede registrarse mediante servicios autorizados.")
        if self.pk and type(self)._base_manager.filter(pk=self.pk).exists():
            raise ValidationError("El historial de cambios de sucursal es inmutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("El historial de cambios de sucursal no puede eliminarse.")


class PermisoProductosSucursalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("Los permisos operativos deben modificarse mediante servicios autorizados.")
    def delete(self):
        raise ValidationError("Los permisos operativos no pueden eliminarse.")
    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError("Los permisos operativos deben crearse mediante servicios autorizados.")
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("Los permisos operativos deben modificarse mediante servicios autorizados.")


class PermisoProductosSucursal(models.Model):
    asignacion = models.OneToOneField(
        AsignacionSucursal,
        on_delete=models.PROTECT,
        related_name="permisos_productos",
    )
    puede_consultar = models.BooleanField(default=False)
    puede_crear = models.BooleanField(default=False)
    puede_modificar = models.BooleanField(default=False)
    puede_activar = models.BooleanField(default=False)
    puede_desactivar = models.BooleanField(default=False)
    fecha_modificacion = models.DateTimeField(auto_now=True)
    objects = PermisoProductosSucursalQuerySet.as_manager()

    class Meta:
        verbose_name = "permiso de productos por sucursal"
        verbose_name_plural = "permisos de productos por sucursal"

    def clean(self):
        super().clean()
        if self.asignacion_id and self.asignacion.usuario.rol == get_user_model().Rol.PROPIETARIO:
            raise ValidationError("Los Propietarios tienen acceso completo automático y no requieren permisos por sucursal.")

    def save(self, *args, **kwargs):
        from .assignment_guards import permisos_productos_sucursal_autorizados
        if not permisos_productos_sucursal_autorizados():
            raise ValidationError("Los permisos operativos solo pueden modificarse mediante servicios autorizados.")
        if self.pk:
            original = type(self)._base_manager.filter(pk=self.pk).values("asignacion_id").first()
            if original and original["asignacion_id"] != self.asignacion_id:
                raise ValidationError("No se puede cambiar la asignación de estos permisos.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("Los permisos operativos no pueden eliminarse.")


class RegistroCambioPermisoProductosSucursalQuerySet(models.QuerySet):
    def update(self, **kwargs):
        raise ValidationError("El historial de permisos no puede modificarse.")
    def delete(self):
        raise ValidationError("El historial de permisos no puede eliminarse.")
    def bulk_create(self, objs, *args, **kwargs):
        raise ValidationError("El historial solo puede crearse mediante servicios autorizados.")
    def bulk_update(self, objs, fields, batch_size=None):
        raise ValidationError("El historial de permisos no puede modificarse.")


class RegistroCambioPermisoProductosSucursal(models.Model):
    asignacion = models.ForeignKey(
        AsignacionSucursal,
        on_delete=models.PROTECT,
        related_name="historial_permisos_productos",
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="cambios_permisos_productos_realizados",
    )
    permisos_anteriores = models.JSONField(null=True, blank=True)
    permisos_nuevos = models.JSONField()
    fecha_hora = models.DateTimeField(auto_now_add=True)
    objects = RegistroCambioPermisoProductosSucursalQuerySet.as_manager()

    class Meta:
        verbose_name = "registro de cambio de permisos de productos"
        verbose_name_plural = "registros de cambios de permisos de productos"
        ordering = ["-fecha_hora"]

    def clean(self):
        super().clean()
        if self.asignacion_id and self.actor_id:
            if self.actor.empresa_id != self.asignacion.usuario.empresa_id:
                raise ValidationError("El responsable y la asignación deben pertenecer a la misma empresa.")
            if not self.actor.is_active or self.actor.rol not in (
                get_user_model().Rol.PROPIETARIO,
                get_user_model().Rol.ADMINISTRADOR,
            ):
                raise ValidationError("El responsable debe ser un Propietario o Administrador activo.")

    def save(self, *args, **kwargs):
        from .assignment_guards import registro_permisos_productos_sucursal_autorizado
        if not registro_permisos_productos_sucursal_autorizado():
            raise ValidationError("El historial solo puede crearse mediante servicios autorizados.")
        if self.pk and type(self)._base_manager.filter(pk=self.pk).exists():
            raise ValidationError("El historial de permisos es inmutable.")
        self.full_clean()
        return super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValidationError("El historial de permisos no puede eliminarse.")
