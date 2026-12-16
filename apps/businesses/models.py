import re

from django.core.exceptions import ValidationError
from django.db import models
from django.conf import settings

from .guards import cambio_estado_autorizado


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
        if "activa" in kwargs:
            raise ValidationError(
                "El estado debe modificarse mediante los servicios autorizados."
            )

        return super().update(**kwargs)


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

    class Meta:
        verbose_name = "Empresa"
        verbose_name_plural = "Empresas"
        ordering = ["nombre"]

    def save(self, *args, **kwargs):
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

    def save(self, *args, **kwargs):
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