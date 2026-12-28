# Seguridad y despliegue de Gestia

## Variables de entorno

La configuración de Django lee estas variables directamente del entorno del proceso:

- `GESTIA_SECRET_KEY`: clave secreta nueva y aleatoria.
- `GESTIA_DEBUG`: `True` solo en desarrollo.
- `GESTIA_ALLOWED_HOSTS`: hosts separados por comas.
- `GESTIA_CSRF_TRUSTED_ORIGINS`: orígenes HTTPS separados por comas.
- `GESTIA_DOMINIO_BASE`: dominio base de Gestia.
- `GESTIA_HSTS_SECONDS`: mantener en `0` hasta verificar HTTPS y todos los subdominios.

El archivo `.env.example` es una referencia; Django no lo carga automáticamente.
No guardar secretos reales en el repositorio.

## Clave secreta expuesta

Una versión anterior de `config/settings.py` contenía una clave secreta y el repositorio es público. Debe considerarse comprometida:

1. Generar una clave nueva con un generador criptográficamente seguro.
2. Configurarla como `GESTIA_SECRET_KEY` en cada entorno.
3. En producción, establecer `GESTIA_DEBUG=False`, hosts permitidos y orígenes CSRF HTTPS.
4. Rotar la clave antes de desplegar esta revisión.
5. Evaluar la limpieza del historial Git para eliminar el secreto antiguo. La limpieza reescribe commits y requiere coordinar a todos los clones; no debe hacerse mediante un force-push improvisado.

Cambiar el archivo actual no elimina la clave de los commits anteriores.

## Antes de producción

- Servir todo el sitio y los subdominios mediante HTTPS.
- Confirmar `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`.
- Activar HSTS solo después de verificar HTTPS y el comportamiento de todos los subdominios.
- Mantener la base de datos y los backups fuera del repositorio.
- Ejecutar `python manage.py check --deploy` con la configuración real de producción.
- Ejecutar toda la suite de pruebas y probar restauración de backup.
