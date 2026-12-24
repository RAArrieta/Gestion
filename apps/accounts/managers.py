from django.contrib.auth.base_user import BaseUserManager


class UsuarioManager(BaseUserManager):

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
