from django.core.exceptions import ValidationError
from PIL import Image, UnidentifiedImageError


def _validar_imagen(archivo, *, formatos, peso_maximo, ancho_maximo, alto_maximo, etiqueta):
    if not archivo:
        return

    if archivo.size > peso_maximo:
        raise ValidationError(
            f"El archivo de {etiqueta} no puede superar "
            f"{peso_maximo // (1024 * 1024)} MB."
        )

    try:
        archivo.seek(0)
        with Image.open(archivo) as imagen:
            formato = (imagen.format or "").upper()
            ancho, alto = imagen.size
            imagen.verify()
    except (UnidentifiedImageError, OSError, ValueError):
        raise ValidationError(f"El archivo de {etiqueta} no es una imagen válida.")
    finally:
        try:
            archivo.seek(0)
        except (AttributeError, OSError):
            pass

    if formato not in formatos:
        formatos_texto = ", ".join(sorted(formato.lower() for formato in formatos))
        raise ValidationError(
            f"El archivo de {etiqueta} debe estar en formato {formatos_texto}."
        )

    extensiones_por_formato = {
        "PNG": {"png"},
        "JPEG": {"jpg", "jpeg"},
        "WEBP": {"webp"},
        "ICO": {"ico"},
    }
    extension = str(getattr(archivo, "name", "")).rsplit(".", 1)[-1].lower()
    if extension not in extensiones_por_formato.get(formato, set()):
        raise ValidationError(
            f"La extensión del archivo de {etiqueta} no coincide con su formato."
        )

    if ancho > ancho_maximo or alto > alto_maximo:
        raise ValidationError(
            f"La imagen de {etiqueta} no puede superar "
            f"{ancho_maximo} × {alto_maximo} píxeles."
        )


def validar_logo_empresa(archivo):
    _validar_imagen(
        archivo,
        formatos={"PNG", "JPEG", "WEBP"},
        peso_maximo=2 * 1024 * 1024,
        ancho_maximo=1600,
        alto_maximo=800,
        etiqueta="logo",
    )


def validar_favicon_empresa(archivo):
    _validar_imagen(
        archivo,
        formatos={"ICO", "PNG", "WEBP"},
        peso_maximo=512 * 1024,
        ancho_maximo=512,
        alto_maximo=512,
        etiqueta="favicon",
    )
