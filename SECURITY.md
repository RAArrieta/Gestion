# Seguridad y despliegue de Gestia

## Variables de entorno

La configuración de Django lee estas variables directamente del entorno del proceso:

- `GESTIA_SECRET_KEY`: clave secreta nueva y aleatoria.
- `GESTIA_DEBUG`: `True` solo en desarrollo. Si no se define, Gestia inicia con `False` por seguridad.
- `GESTIA_DATABASE_URL`: conexión PostgreSQL con formato `postgresql://usuario:contraseña@host:5432/base`. Es obligatoria cuando `GESTIA_DEBUG=False`.
- `GESTIA_DB_CONN_MAX_AGE`: duración en segundos de las conexiones persistentes; por defecto, `60`.
- `GESTIA_TRUST_PROXY_SSL_HEADER`: `True` únicamente cuando Gestia está detrás de un proxy inverso confiable que elimina y establece correctamente `X-Forwarded-Proto`; en caso contrario, mantener `False`.
- `GESTIA_ALLOWED_HOSTS`: hosts separados por comas.
- `GESTIA_CSRF_TRUSTED_ORIGINS`: orígenes HTTPS separados por comas.
- `GESTIA_DOMINIO_BASE`: dominio base de Gestia.
- `GESTIA_HSTS_SECONDS`: mantener en `0` hasta verificar HTTPS y todos los subdominios.

El archivo `.env.example` es una referencia; Django no lo carga automáticamente.
No guardar secretos reales en el repositorio.

## Base de datos

Gestia utiliza PostgreSQL en producción. El controlador es Psycopg 3 (`psycopg[binary]`).

SQLite queda disponible únicamente para desarrollo local cuando `GESTIA_DEBUG=True` y no se define `GESTIA_DATABASE_URL`. En producción, la aplicación exige una URL PostgreSQL y no inicia con SQLite.

Ejemplo de conexión:

```text
postgresql://gestia_usuario:contraseña@localhost:5432/gestia
```

Si la contraseña contiene caracteres reservados de URL (por ejemplo `@`, `:`, `/` o `#`), deben codificarse porcentualmente antes de incorporarla a la URL. Mantener la URL fuera del repositorio y protegerla como cualquier otro secreto.

### Migración desde SQLite

La incorporación del motor PostgreSQL no copia automáticamente los datos de `db.sqlite3`. Antes de cambiar el entorno local o desplegar:

1. Hacer un backup íntegro de SQLite y verificar que pueda leerse.
2. Crear una base PostgreSQL vacía y un usuario exclusivo de Gestia con permisos sobre esa base.
3. Instalar dependencias y configurar `GESTIA_DATABASE_URL`.
4. Ejecutar las migraciones Django sobre PostgreSQL.
5. Exportar los datos de SQLite con `dumpdata` y cargarlos en PostgreSQL con `loaddata`, revisando especialmente secuencias, relaciones y datos de autenticación.
6. Ejecutar toda la suite de pruebas y validar manualmente inicio de sesión, empresas, sucursales, usuarios, dominios y auditorías.
7. Mantener el backup original hasta verificar la integridad y restauración de PostgreSQL.

No borrar ni reemplazar la base SQLite original durante la migración. La migración de datos debe realizarse con la aplicación detenida o en una ventana controlada para evitar escrituras concurrentes.

## Clave secreta expuesta

Una versión anterior de `config/settings.py` contenía una clave secreta y el repositorio es público. Debe considerarse comprometida:

1. Generar una clave nueva con un generador criptográficamente seguro.
2. Configurarla como `GESTIA_SECRET_KEY` en cada entorno.
3. En producción, establecer `GESTIA_DEBUG=False`, hosts permitidos y orígenes CSRF HTTPS.
4. Rotar la clave antes de desplegar esta revisión.
5. Evaluar la limpieza del historial Git para eliminar el secreto antiguo. La limpieza reescribe commits y requiere coordinar a todos los clones; no debe hacerse mediante un force-push improvisado.

Cambiar el archivo actual no elimina la clave de los commits anteriores.

## Desarrollo local

Definir explícitamente `GESTIA_DEBUG=True` en el entorno local. Sin esa variable, el valor predeterminado es `False`, por lo que también se exige una `GESTIA_SECRET_KEY` y una conexión PostgreSQL, y se activan las cookies seguras y la redirección HTTPS.

## Proxy HTTPS

Si el servidor se publica detrás de un proxy inverso (por ejemplo, Nginx o un balanceador), establecer `GESTIA_TRUST_PROXY_SSL_HEADER=True` solo si el proxy de confianza sobrescribe el encabezado `X-Forwarded-Proto` y la aplicación no puede recibir tráfico directo no confiable. Esto permite que Django reconozca correctamente las conexiones HTTPS terminadas en el proxy.

## Antes de producción

- Servir todo el sitio y los subdominios mediante HTTPS.
- Confirmar `ALLOWED_HOSTS` y `CSRF_TRUSTED_ORIGINS`.
- Activar HSTS solo después de verificar HTTPS y el comportamiento de todos los subdominios.
- Usar PostgreSQL administrado o un servidor PostgreSQL con backups automáticos, monitoreo y recuperación probada.
- Mantener la base de datos y los backups fuera del repositorio.
- Ejecutar `python manage.py check --deploy` con la configuración real de producción.
- Ejecutar toda la suite de pruebas y probar restauración de backup.
