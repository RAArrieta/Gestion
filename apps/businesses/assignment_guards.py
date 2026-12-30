from contextlib import contextmanager
from contextvars import ContextVar

_asignacion = ContextVar("asignacion_sucursal_autorizada", default=False)
_cambio = ContextVar("cambio_asignacion_sucursal_autorizado", default=False)
_registro = ContextVar("registro_asignacion_sucursal_autorizado", default=False)

def asignacion_sucursal_autorizada():
    return _asignacion.get()
@contextmanager
def permitir_asignacion_sucursal():
    token = _asignacion.set(True)
    try: yield
    finally: _asignacion.reset(token)
def cambio_asignacion_sucursal_autorizado():
    return _cambio.get()
@contextmanager
def permitir_cambio_asignacion_sucursal():
    token = _cambio.set(True)
    try: yield
    finally: _cambio.reset(token)
def registro_asignacion_sucursal_autorizado():
    return _registro.get()
@contextmanager
def permitir_registro_asignacion_sucursal():
    token = _registro.set(True)
    try: yield
    finally: _registro.reset(token)

_cambio_selector = ContextVar("cambio_selector_sucursal_autorizado", default=False)

def cambio_selector_sucursal_autorizado():
    return _cambio_selector.get()

@contextmanager
def permitir_cambio_selector_sucursal():
    token = _cambio_selector.set(True)
    try:
        yield
    finally:
        _cambio_selector.reset(token)

_permisos_productos = ContextVar("permisos_productos_sucursal_autorizados", default=False)
_registro_permisos_productos = ContextVar("registro_permisos_productos_sucursal_autorizado", default=False)


def permisos_productos_sucursal_autorizados():
    return _permisos_productos.get()


@contextmanager
def permitir_permisos_productos_sucursal():
    token = _permisos_productos.set(True)
    try:
        yield
    finally:
        _permisos_productos.reset(token)


def registro_permisos_productos_sucursal_autorizado():
    return _registro_permisos_productos.get()


@contextmanager
def permitir_registro_permisos_productos_sucursal():
    token = _registro_permisos_productos.set(True)
    try:
        yield
    finally:
        _registro_permisos_productos.reset(token)
