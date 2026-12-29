import os
import shutil
import subprocess
from datetime import datetime, timedelta, timezone
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError


class Command(BaseCommand):
    help = "Genera y verifica un backup PostgreSQL de Gestia y aplica retención local."

    def add_arguments(self, parser):
        parser.add_argument(
            "--output-dir",
            default=None,
            help="Directorio de destino. Por defecto: <proyecto>/backups.",
        )
        parser.add_argument(
            "--retention-days",
            type=int,
            default=30,
            help="Días de retención de backups locales (por defecto: 30).",
        )
        parser.add_argument(
            "--no-prune",
            action="store_true",
            help="No eliminar backups anteriores al período de retención.",
        )

    def handle(self, *args, **options):
        database = settings.DATABASES["default"]
        if database.get("ENGINE") != "django.db.backends.postgresql":
            raise CommandError(
                "Este comando requiere PostgreSQL; no genera backups de SQLite."
            )

        retention_days = options["retention_days"]
        if retention_days < 1:
            raise CommandError("--retention-days debe ser al menos 1.")

        pg_dump = shutil.which("pg_dump")
        pg_restore = shutil.which("pg_restore")
        if not pg_dump or not pg_restore:
            raise CommandError(
                "No se encontraron pg_dump y pg_restore en PATH. "
                "Instalá las herramientas cliente de PostgreSQL."
            )

        output_dir = Path(options["output_dir"]) if options["output_dir"] else (
            settings.BASE_DIR / "backups"
        )
        if not output_dir.is_absolute():
            output_dir = settings.BASE_DIR / output_dir
        output_dir.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().astimezone().strftime("%Y%m%d_%H%M%S")
        backup_path = output_dir / f"gestia_{timestamp}.dump"

        env = os.environ.copy()
        password = database.get("PASSWORD")
        if password:
            env["PGPASSWORD"] = str(password)
        sslmode = database.get("OPTIONS", {}).get("sslmode")
        if sslmode:
            env["PGSSLMODE"] = str(sslmode)

        command = [
            pg_dump,
            "--format=custom",
            "--no-owner",
            "--no-acl",
            "--no-password",
            "--file",
            str(backup_path),
            "--dbname",
            str(database["NAME"]),
        ]
        if database.get("HOST"):
            command.extend(["--host", str(database["HOST"])])
        if database.get("PORT"):
            command.extend(["--port", str(database["PORT"])])
        if database.get("USER"):
            command.extend(["--username", str(database["USER"])])

        result = subprocess.run(
            command,
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode != 0:
            backup_path.unlink(missing_ok=True)
            detalle = result.stderr.strip() or "pg_dump terminó con error."
            raise CommandError(detalle)

        if not backup_path.is_file() or backup_path.stat().st_size == 0:
            backup_path.unlink(missing_ok=True)
            raise CommandError("El archivo de backup está vacío o no se generó.")

        verification = subprocess.run(
            [pg_restore, "--list", str(backup_path)],
            env=env,
            capture_output=True,
            text=True,
            check=False,
        )
        if verification.returncode != 0:
            backup_path.unlink(missing_ok=True)
            detalle = verification.stderr.strip() or "No se pudo verificar el archivo."
            raise CommandError(f"El backup no superó la verificación: {detalle}")

        eliminados = 0
        if not options["no_prune"]:
            limite = datetime.now().timestamp() - timedelta(days=retention_days).total_seconds()
            for anterior in output_dir.glob("gestia_*.dump"):
                if anterior == backup_path:
                    continue
                try:
                    if anterior.stat().st_mtime < limite:
                        anterior.unlink()
                        eliminados += 1
                except OSError as error:
                    self.stderr.write(
                        self.style.WARNING(f"No se pudo aplicar retención a {anterior.name}: {error}")
                    )

        self.stdout.write(
            self.style.SUCCESS(
                f"Backup generado y verificado: {backup_path} "
                f"({backup_path.stat().st_size} bytes). "
                f"Backups antiguos eliminados: {eliminados}."
            )
        )
