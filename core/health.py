import logging
import os
from pathlib import Path

from django.conf import settings
from django.db import DatabaseError, connection
from django.http import JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_safe


logger = logging.getLogger(__name__)


@never_cache
@require_safe
def health(request):
    """Solo el estado global es público. Los detalles quedan en el servidor."""
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1 FROM django_migrations LIMIT 1")
            if not cursor.fetchone():
                raise DatabaseError("Sin migraciones aplicadas")
        media = Path(settings.MEDIA_ROOT)
        if not media.is_dir() or not os.access(media, os.R_OK | os.W_OK | os.X_OK):
            raise OSError("Almacenamiento de adjuntos inaccesible")
    except (DatabaseError, OSError):
        logger.exception("Falló la comprobación de disponibilidad")
        return JsonResponse({"status": "unavailable"}, status=503)
    return JsonResponse({"status": "ok"})
