# Copias de seguridad y restauración de Gestia

## Backup PostgreSQL

Gestia incorpora el comando:

```powershell
python manage.py backup_postgres
```

El comando:

- exige que la conexión configurada sea PostgreSQL;
- utiliza `pg_dump` en formato custom;
- toma las credenciales desde la configuración ya cargada por Django, sin imprimir la contraseña;
- guarda el archivo en `backups/` dentro del proyecto;
- comprueba que el archivo no esté vacío y que `pg_restore --list` pueda leerlo;
- conserva por defecto los últimos 30 días y elimina los archivos locales más antiguos.

Opciones:

```powershell
python manage.py backup_postgres --retention-days 45
python manage.py backup_postgres --output-dir "D:\Backups\Gestia"
python manage.py backup_postgres --no-prune
```

Se requieren las herramientas cliente de PostgreSQL (`pg_dump` y `pg_restore`) en el `PATH`. El comando no realiza backups de SQLite.

### Programación recomendada

En el servidor o equipo que aloja la base, programar el comando una vez al día fuera del horario de uso. En Windows se puede utilizar el Programador de tareas:

1. Crear una tarea diaria, por ejemplo a las 02:00.
2. Como programa, indicar la ruta absoluta a `python.exe` del entorno virtual.
3. Como argumentos: `manage.py backup_postgres`.
4. Como directorio de inicio: la carpeta raíz del proyecto.
5. Configurar notificación o revisión del código de salida y del archivo generado.

La retención local de 30 días es un valor inicial configurable. Para producción, mantener además una copia fuera del servidor (almacenamiento remoto o ubicación independiente), cifrada y con acceso restringido. Una copia en el mismo disco no protege ante pérdida o daño de ese disco.

Los backups contienen datos de empresas y usuarios. No deben subirse a Git, enviarse por canales inseguros ni almacenarse en carpetas públicas. Proteger el directorio con permisos del sistema operativo y cifrado de disco/volumen.

## Verificación y restauración

La verificación automática del comando comprueba que PostgreSQL pueda leer el índice del archivo. Esto **no reemplaza una restauración real**.

Para probar una restauración sin tocar la base original:

1. Elegir un backup reciente y copiarlo a un entorno de prueba protegido.
2. Crear una base PostgreSQL descartable, por ejemplo `gestia_restore_test`.
3. Restaurar el archivo en esa base vacía:

```powershell
createdb -h localhost -U gestia_usuario gestia_restore_test
pg_restore --no-owner --no-acl --dbname="postgresql://gestia_usuario:CONTRASEÑA@localhost:5432/gestia_restore_test" "D:\Backups\Gestia\gestia_YYYYMMDD_HHMMSS.dump"
```

4. Apuntar temporalmente una configuración de prueba de Gestia a esa base y ejecutar:

```powershell
python manage.py check
python manage.py migrate --check
python manage.py test apps
```

5. Comprobar además que existan empresas, sucursales, usuarios, dominios y registros de auditoría esperados.
6. Eliminar la base descartable solo después de completar la verificación.

No ejecutar la restauración sobre la base de producción ni sobre la única base local que contenga datos útiles. Para reemplazar una base existente se necesita una ventana de mantenimiento, un backup previo y una confirmación explícita del destino.

## Estado de esta revisión

El comando de backup y la guía de restauración quedan incorporados al proyecto. La restauración real debe ejecutarse desde el entorno local o el servidor que tenga acceso al PostgreSQL y a un backup real; no es posible certificarla desde el repositorio remoto sin esos datos.
