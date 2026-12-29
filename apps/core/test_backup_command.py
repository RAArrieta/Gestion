import os
import tempfile
from datetime import timedelta
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from django.core.management import call_command, CommandError
from django.test import SimpleTestCase, override_settings
from django.utils import timezone


class BackupPostgresCommandTests(SimpleTestCase):
    @override_settings(DATABASES={
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": "gestia",
            "USER": "gestia_user",
            "PASSWORD": "secret-test",
            "HOST": "localhost",
            "PORT": "5432",
            "OPTIONS": {},
        }
    })
    def test_genera_y_verifica_backup(self):
        with tempfile.TemporaryDirectory() as directorio:
            def ejecutar(command, **kwargs):
                if command[0] == "pg_dump":
                    destino = Path(command[command.index("--file") + 1])
                    destino.write_bytes(b"backup-test")
                return SimpleNamespace(returncode=0, stderr="")

            with patch("apps.core.management.commands.backup_postgres.shutil.which", side_effect=["pg_dump", "pg_restore"]), patch(
                "apps.core.management.commands.backup_postgres.subprocess.run",
                side_effect=ejecutar,
            ):
                call_command("backup_postgres", output_dir=directorio)

            archivos = list(Path(directorio).glob("gestia_*.dump"))
            self.assertEqual(len(archivos), 1)
            self.assertEqual(archivos[0].read_bytes(), b"backup-test")

    @override_settings(DATABASES={
        "default": {"ENGINE": "django.db.backends.sqlite3", "NAME": ":memory:"}
    })
    def test_rechaza_sqlite(self):
        with self.assertRaises(CommandError):
            call_command("backup_postgres")

    @override_settings(DATABASES={
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "NAME": "gestia",
            "USER": "gestia_user",
            "PASSWORD": "",
            "HOST": "localhost",
            "PORT": "5432",
            "OPTIONS": {},
        }
    })
    def test_aplica_retencion_de_archivos_antiguos(self):
        with tempfile.TemporaryDirectory() as directorio:
            antiguo = Path(directorio) / "gestia_antiguo.dump"
            antiguo.write_bytes(b"old")
            hace_cuarenta_dias = (timezone.now() - timedelta(days=40)).timestamp()
            os.utime(antiguo, (hace_cuarenta_dias, hace_cuarenta_dias))

            def ejecutar(command, **kwargs):
                if command[0] == "pg_dump":
                    Path(command[command.index("--file") + 1]).write_bytes(b"new")
                return SimpleNamespace(returncode=0, stderr="")

            with patch("apps.core.management.commands.backup_postgres.shutil.which", side_effect=["pg_dump", "pg_restore"]), patch(
                "apps.core.management.commands.backup_postgres.subprocess.run",
                side_effect=ejecutar,
            ):
                call_command("backup_postgres", output_dir=directorio)

            self.assertFalse(antiguo.exists())
            self.assertEqual(len(list(Path(directorio).glob("gestia_*.dump"))), 1)
