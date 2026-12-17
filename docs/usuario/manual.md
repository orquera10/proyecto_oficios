# Manual de usuario - Sistema de gestion de oficios

## 1. Objetivo

Este manual describe en detalle las funciones del sistema para registrar oficios, administrar casos y personas vinculadas, y consultar reportes de gestion. Esta pensado para usuarios operativos y administradores.

## 2. Acceso e inicio de sesion

- Ingrese con su usuario y clave en la pantalla de login.
- Si el acceso es correcto, el sistema lo redirige a la pantalla principal.
- Para cerrar sesion, use la opcion "Cerrar sesion" del menu de usuario.

## 3. Roles y permisos

Los permisos se aplican segun el sector del usuario y su perfil:

- Despacho Niñez, Coordinador, Director Niñez e Informática pueden crear oficios y gestionar casos y personas.
- Despacho e Informática pueden editar una carga y vincular o desvincular casos antes del envío, fuera del circuito de corrección.
- Coordinación OPD puede editar instituciones, asignar oficios y responderlos. Durante una corrección, OPD reasigna el oficio. Puede responder OPD o un profesional habilitado de la institución asignada.
- Coordinador da la primera aprobación. Director Niñez da la segunda. Si se revoca la primera, también se anula la segunda.
- Despacho e Informática pueden enviar oficios con ambas aprobaciones. Coordinación OPD también puede enviar los marcados por incompetencia con ambas aprobaciones.
- Informática puede asignar y responder fuera de una corrección. Es el único sector que puede eliminar una carga sin respuestas o dar de baja a un profesional sin respuestas asociadas.
- Los profesionales ingresan con una clave individual y acceden a los pendientes de sus instituciones con internet. Pueden responder, devolver o derivar a OPD. Los usuarios sin sector reconocido no pueden abrir casos, oficios, personas ni adjuntos.

Si una accion no esta permitida, el sistema muestra un mensaje de error y evita el cambio.

## 4. Navegacion general

El menu principal incluye:

- Casos: listado, alta y detalle.
- Oficios: listado general y por estado.
- Personas: ninos y partes.
- Referencias: catalogos (instituciones, juzgados, categorias, profesionales).
- Los reportes están disponibles para Informática, Coordinador y Director Niñez.
 - Usuario: perfil, cambio de contrasena y manual.
- Tema oscuro: disponible desde el menu de usuario.

## 5. Casos

Los casos agrupan informacion de ninos y partes, y pueden tener oficios asociados.

Funciones disponibles:

- Listar casos: muestra filtros por texto y estado (ABIERTO, EN_PROCESO, CERRADO).
- Crear caso: complete los datos del caso y agregue ninos y partes desde el formulario.
- Editar caso: actualice datos generales, ninos y partes relacionados.
- Ver detalle: muestra informacion completa y relaciones.
- Eliminar caso: solo si no tiene oficios asociados.

Notas:

- El estado del caso se ajusta automaticamente segun el estado de sus oficios.
- Los casos se ordenan por fecha de creacion.

Paso a paso: crear un caso

1. Ingrese a Casos -> Nuevo Caso.
2. Complete los datos generales del caso.
3. Agregue uno o mas ninos y partes desde los bloques correspondientes.
4. Guarde el caso. El sistema lo redirige al detalle.

Paso a paso: editar un caso

1. Ingrese al detalle del caso.
2. Seleccione Editar.
3. Actualice datos generales y relaciones.
4. Guarde los cambios.

## 6. Personas

El modulo Personas permite administrar Ninos y Partes.

Funciones:

- Listar y filtrar ninos y partes.
- Crear, editar y eliminar registros.
- Ver detalle con los casos asociados.
- Validacion de duplicados: no se permite crear ninos o partes con el mismo nombre y apellido.
- Domicilios en ninos: se registran domicilio principal y domicilio secundario.

Estos registros se utilizan como referencia en Casos y filtros de busqueda.

Paso a paso: crear un nino o parte

1. Ingrese a Personas -> Ninos o Personas -> Partes.
2. Seleccione Nuevo.
3. Complete el formulario y guarde.

## 7. Oficios

El modulo Oficios centraliza el ciclo de vida del oficio.

Funciones principales:

- Crear oficio: se registra en estado "cargado". Puede seleccionar varias instituciones; se genera un oficio por cada institucion.
- Listar y filtrar: por texto, estado, fechas, institucion, juzgado y nino asociado.
- Ver detalle: muestra datos generales, movimientos, respuestas y vinculaciones.
- Cambiar estado / Enviar: genera un movimiento con detalle y PDF opcional.
- Responder oficio: registra respuesta, permite adjuntar PDF de respuesta y define si queda respondido, devuelto o derivado.
- Asignar caso: vincula un oficio a un caso existente.
- Desvincular caso: remueve la relacion con el caso.
- Solo Informática puede eliminar oficios en estado Cargado sin respuestas. Se conservan los archivos y el historial de cambios.
- Todo envío requiere las dos validaciones. Una vez enviado, el oficio queda cerrado a nuevos movimientos.

Estados habituales del oficio:

- Cargado, asignado, derivado, respondido, enviado, devuelto, en revisión e incompetencia.

Paso a paso: crear un oficio

1. Abra el caso correspondiente y seleccione Nuevo Documento.
2. Complete los datos principales (nro, denuncia, legajo, caratula).
3. Defina el plazo: puede ingresarlo en dias u horas (por defecto 5 dias) y el sistema calcula el vencimiento.
4. Seleccione institucion o instituciones.
5. Adjunte el PDF si corresponde.
6. Guarde. Si se eligieron varias instituciones, se crea un oficio por cada una.

Paso a paso: asignar un oficio

1. Abra el detalle del oficio.
2. Seleccione Asignar.
3. Elija la institucion y confirme. Se muestra el email registrado de la institucion (solo lectura).
4. Guarde. El sistema solo intenta enviar el adjunto si se marcó la opción de correo.

Paso a paso: responder un oficio

1. Abra el detalle del oficio asignado.
2. Seleccione Responder.
3. Escriba las observaciones o adjunte un informe PDF.
4. Si corresponde, elija Devolver o Derivación.
5. Guarde. El oficio queda respondido, devuelto o derivado.

Paso a paso: enviar un oficio

1. Abra el detalle del oficio respondido.
2. Seleccione Enviar.
3. Complete el detalle (se precarga por defecto) y adjunte PDF si corresponde.
4. Confirme. El oficio pasa a enviado y se registra fecha de envio.

Validacion previa al envio:

- El oficio debe estar respondido y tener ambas aprobaciones. Antes de aprobar, cada revisor puede solicitar una corrección con el motivo. Coordinación OPD debe reasignar el oficio. La respuesta corregida requiere nuevamente ambas validaciones.

Paso a paso: vincular/desvincular caso

1. Desde el detalle del oficio, use Vincular a caso existente.
2. Seleccione el caso y confirme.
3. Para desvincular, use la accion Desvincular en el panel del caso.

## 8. Catalogos (Oficios)

Desde el modulo de Oficios se administran catalogos:

- Instituciones
- Juzgados
- Categorias de juzgados
- Profesionales

Las acciones disponibles dependen del sector del usuario.

Novedades en catalogos:

- Instituciones: incluyen email.
- Validacion de nombres: instituciones, juzgados/agentes y categorias validan duplicados por nombre.
- Normalizacion: los nombres se guardan en mayusculas.

Recomendaciones:

- Mantenga catalogos actualizados para facilitar el filtrado.
- Revise instituciones y juzgados antes de crear oficios.

## 9. Reportes

El panel de reportes muestra indicadores y resumenes:

- Totales por estado de oficio.
- Oficios vencidos y proximos a vencer.
- Totales por institucion y juzgado.
- Movimientos y respuestas recientes.

Puede filtrar por rango de fechas para acotar la informacion.

## 10. Adjuntos e historial

- El oficio admite PDF, ZIP o RAR. Las respuestas y los movimientos admiten PDF. El límite es de 10 MB por archivo.
- Al reemplazar un archivo, la versión anterior queda disponible en el movimiento de edición. Los vínculos de casos y las validaciones también quedan registrados con el usuario responsable.
- Abra los documentos desde el detalle del oficio con una sesión activa. El sistema registra el acceso al archivo y las solicitudes de descarga.

## 11. Errores frecuentes y soluciones

- Permisos insuficientes: verifique su sector o contacte al administrador.
- No se puede eliminar un caso: el caso tiene oficios asociados.
- Despacho puede registrar el envío de un oficio respondido con ambas validaciones. La respuesta la carga OPD, Informática o un profesional habilitado según el estado.
- Error por tamanos o tipo de archivo: confirme que el PDF sea menor a 10 MB.

## 12. Buenas practicas

- Mantenga actualizados los datos de casos y personas antes de crear oficios.
- Registre movimientos con detalle claro para trazabilidad.
- Use los filtros para priorizar oficios proximos a vencer.
- Revise el estado del oficio antes de avanzar al siguiente paso.

## 13. Modo oscuro

Puede activar el modo oscuro desde el menu de usuario (switch "Tema oscuro").
El sistema guarda su preferencia en el navegador para mantener el tema elegido.

## 14. Perfil y cambio de contrasena

Desde el menu de usuario puede ingresar a Perfil para ver sus datos.
Si su cuenta lo permite, tambien puede cambiar la contrasena desde las opciones de cuenta.
