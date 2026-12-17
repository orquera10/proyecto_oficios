# Recuperación de Oficios en SNAF

Docker consulta /health/ cada 30 segundos. HTTP 200 indica que Django
puede consultar las migraciones y acceder al directorio de adjuntos.
HTTP 503 requiere revisar los logs de Django, PostgreSQL y el volumen de media.

Coolify ejecuta `python /app/manage.py respaldar_oficios --conservar 7`
con cron `15 6 * * *` UTC (03:15 Argentina). Requiere PostgreSQL 17,
la base oficios y dos volúmenes independientes en /app/media y
/var/backups/oficios. No incluye otras bases, roles, secretos ni configuración.
Es una copia local sensible sin cifrado propio. Restringir el acceso al host.
Para cubrir pérdidas del servidor hace falta una copia cifrada fuera de SNAF.

Cada directorio oficios-<fecha UTC> contiene oficios.dump y media.
El proceso restaura en PostgreSQL temporal por socket privado, consulta
oficios y casos y cruza las referencias de adjuntos con la copia.
verificado.json contiene los hashes SHA-256 y cantidades.
incompleto.json indica adjuntos faltantes y la tarea informa error.
Se conservan por separado hasta siete copias de cada clase.
La base y los archivos se leen sucesivamente. Ante cambios simultáneos,
repetir sin escrituras. Revisar diariamente el historial de tareas,
la antigüedad del último respaldo verificado y el espacio disponible.

## Ensayo manual

1. Montar el volumen de respaldos en solo lectura en un entorno aislado.
   Elegir una carpeta con verificado.json y comparar dump_sha256 y los valores
   de media_sha256 con sha256sum de cada archivo antes de restaurar.
2. En una instancia PostgreSQL 17 de prueba vacía y sin acceso a producción,
   desde esa carpeta, ejecutar con un usuario local autorizado
   `createdb -h /var/run/postgresql oficios_prueba` y luego
   `pg_restore -h /var/run/postgresql --exit-on-error --no-owner --no-acl -d oficios_prueba oficios.dump`.
3. Copiar media a un volumen vacío de prueba. Configurar una instancia aparte
   de la misma versión de Django con esa base y ese volumen, sin correo saliente.
   Comparar el total de oficios con el manifiesto, revisar casos y abrir
   adjuntos de oficios, movimientos y respuestas. Eliminar el entorno temporal
   al terminar. El ensayo no sustituye los datos activos.
