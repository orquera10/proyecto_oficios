from django.contrib.auth.backends import ModelBackend
from django.contrib.auth.hashers import check_password


# Huella de la antigua clave compartida del importador de OPD.
CLAVE_IMPORTADA = 'pbkdf2_sha256$1000000$8u24HPzY8Uq2LP2X5y90xy$T/uVx3ZwQO77IMheb6rBEZvbcc3uv2kFILiUu+K5YiE='


class OficiosBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        user = super().authenticate(request, username, password, **kwargs)
        if user and getattr(getattr(user, 'perfil', None), 'es_profesional', False):
            if check_password(password, CLAVE_IMPORTADA):
                return None
        return user
