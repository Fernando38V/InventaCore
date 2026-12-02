# PENDIENTES — InventaCore

Última actualización: 21/11/2026
Dudas abiertas, propuestas por validar y preguntas para la Contadora o Adad. No implementar como definitivo nada de aquí.

## Cerrados el 29/10 y 01/11/2026 (pasaron a DECISIONES.md)

- PEND-002 Folios: consecutivo compartido, límite 999 validado, se respetan identificadores históricos, no hay Activo sin marbete (DEC-010).
- PEND-003 Estados: Útil, Obsoleto y No localizado; sin AUTB ni BAJA; no se da de baja un No localizado (DEC-006, DEC-012).
- PEND-006 Resguardos: dos firmas, documento consolidado, sin Monto revalúo, formato propio (DEC-007).
- PEND-008 Campos: color y descripción obligatorios; marca, modelo, serie y fecha opcionales (DEC-011).
- PEND-009 Cambios de estado desde la ficha: Obsoleto desde la ficha con motivo y bitácora (DEC-013).
- Roles en el cliente: Consulta no accede a catálogos, personal, bitácora ni usuarios (DEC-019).
- Error 500 al registrar un tipo de artículo duplicado: corregido en TipoArticuloSerializer (400 con mensaje). Era el único UniqueConstraint del modelo.
- PEND-004 Costo en bienes donados: opcional, ni se exige ni se bloquea; vacío queda NULL (DEC-021, 04/11/2026).
- Costo de adquisición después del alta: se corrige desde la ficha con motivo y bitácora (DEC-013, 03/11/2026). Pendiente de que Adad lo implemente.
- Dashboard y reportes: alcance mínimo en DEC-020.
- Nombre de la Contadora en la firma: dato del sistema (DEC-007).

## Para validar con Adad

PEND-015 — Una sola fuente del esquema: SQL o migraciones
Prioridad: ALTA

- Hoy las tablas se definen dos veces: en InventaCore_db.sql y en los modelos/migraciones de Django (todas las tablas son managed). Si se ejecuta el SQL y luego `migrate`, Django intenta crear tablas que ya existen.
- Propuesta: las migraciones de Django son la fuente que crea la base; el SQL queda como documento de referencia para la tesina, regenerado o revisado al final (`python manage.py sqlmigrate`).
- Antes de tener datos reales, compactar las migraciones de catalogos (0002 siembra categorías de cómputo, 0003 siembra cuentas contables, 0006 las borra).

PEND-016 — Cambios al SQL y a los modelos por las decisiones del 01/11/2026
Prioridad: ALTA
Estado (03/11/2026): Adad ya los aplicó en modelos y migraciones (commit 9c94d01: sin AUTB ni BAJA, folio sin repetir, permisos renombrados). Falta revisar InventaCore_db.sql y los textos del encabezado.

- estado_operativo: quitar AUTB. Quedan UTIL, OBS y NOLOC.
- tipo_movimiento: quitar BAJA y sacarla de los CHECK de movimiento (cambia_algo y requiere_resguardo).
- Validación (servicio): un artículo NOLOC no puede pasar a OBS.
- Folio: el generador no puede repetir un identificador existente (los históricos de la carga también cuentan).
- Textos: docstring de Articulo ("baja con AUTB"), descripción de UBI-NOLOC en el SQL ("Cambio de ubicación" debe decir REUB), encabezado del SQL (título, "Contadora", "OBS (Observador)"), nombre de la clase de permisos y textos que dicen "Observador".

PEND-001 — Diseño relacional de resguardos
Estado: IMPLEMENTADA (05/11/2026, API de Adad y cliente). Probado de punta a punta: se emitió un resguardo consolidado con 3 de 4 asignaciones, el PDF trae las dos firmas y no incluye Monto revalúo. Falta la prueba manual de Fernando en navegador y guardar la evidencia para la tesina
Prioridad: ALTA

- RESGUARDO: folio (PK), fecha_emision, resguardante (FK PERSONAL), usuario_emisor (FK USUARIO), ruta_pdf (única), hash_pdf, y opcionalmente fecha_firma.
- RESGUARDO_DETALLE: num (PK), resguardo (FK), movimiento (FK, UNIQUE). Sin FK a ARTICULO: se obtiene por el movimiento.
- Se elimina la relación 1:1 entre MOVIMIENTO y RESGUARDO (hoy en `movimientos.models.Resguardo`).
- Nombre de la Contadora que firma: dato configurable del sistema (settings.py), nombre completo. Decidido el 03/11/2026.
- PDF en carpeta del servidor, sin sobrescribir; la reimpresión entrega el archivo original.

PEND-005 — Identificadores técnicos
Estado: PROPUESTA
Prioridad: MEDIA

- MOVIMIENTO: Adad dejó folio como PK. Propuesta: aceptarlo y cerrar el punto, actualizando DER y diccionario.
- PERSONAL: numero_empleado está NOT NULL y único. Confirmar que todo empleado tiene número, porque la carga masiva lo usará para identificar al resguardante.

PEND-013 — Diseño técnico de la carga masiva
Estado: PROPUESTA
Prioridad: ALTA

- Librería para leer y escribir Excel: openpyxl (agregar a requirements.txt).
- Identificar al resguardante por número de empleado (la lista muestra número y nombre), no por nombre escrito.
- Coincidencia sin distinguir mayúsculas ni espacios extra en las columnas de catálogo.
- Validación por fila con el mismo servicio que el alta manual, para no tener dos reglas distintas.
- Cada fila válida se guarda en su propia transacción (o todo el archivo en una sola): decidir. Propuesta: vista previa y luego una transacción por archivo con solo las filas válidas.
- Duplicados dentro del mismo archivo, además de contra la base.
- Límite de filas por archivo y tiempo de respuesta: medir en la prueba de carga.
- Registrar en BITACORA la carga (archivo, usuario, filas aceptadas y rechazadas).

PEND-014 — Formato de la exportación
Prioridad: MEDIA

- Confirmar con la Contadora que las columnas de DEC-018 le sirven para la dirección estatal (no compartió un formato oficial; se toma como base el Excel de referencia del Contexto).

PEND-021 — Ajustes a la carga masiva y a la plantilla (04/11/2026)
Prioridad: ALTA (antes de entregar la plantilla a la Contadora)
Estado (06/11/2026): casi todo implementado. Cliente: costo en Donados, casilla de folios nuevos, columna de avisos y pantalla de carga. API (Adad, commit a043816): S/S y similares como vacío, aviso de posible duplicado, hojas Listas y Tipos ocultas.
Actualización (21/11/2026): Fernando probó la plantilla en Excel de Windows (ver abajo). Las hojas Listas y Tipos ya no se ocultan: quedan visibles y protegidas (DEC-022). Falta probar la validación de fecha (propuesta, al final de esta lista).

- S/S, S/M, N/A o guion en marca, modelo o serie: tratarlos como vacío (`_texto()` en `api/articulos/carga_masiva.py`) con aviso que no bloquea.
- Comodato o Enser sin folio: la vista previa muestra "se asignarán N folios nuevos" y una casilla obligatoria; el resultado lista los folios asignados. Sin la casilla, el botón Confirmar no se habilita.
- Posible duplicado en filas sin folio ni serie: aviso por fila (no rechazo) cuando coinciden tipo, descripción, marca, modelo, color, ubicación y resguardante con un artículo existente o con otra fila del archivo.
- Plantilla: ocultar las hojas Listas y Tipos (reemplazado el 21/11/2026: visibles y protegidas, DEC-022); instrucciones en 5 pasos con "pegar solo valores", columnas obligatorias marcadas y una fila de ejemplo; entregarla vacía y generada con los catálogos reales (se genera con `generar_plantilla()`, no se edita el .xlsx).
- Propuesta (no es decisión): "revertir lote" solo para Administrador dentro de las primeras 24 horas, porque hoy un artículo cargado por error no se puede borrar ni dar de baja. Pendiente de decidir.
- Quitar el bloqueo del costo en bienes Donados en el cliente (DEC-021): HECHO.
- Preguntar a la Contadora: si usa Excel o Google Sheets (el desplegable dependiente usa INDIRECT) y si todos los bienes tienen folio o marbete.
- Probar en Excel real que los desplegables dependientes funcionan: HECHO el 21/11/2026 (Fernando, Excel de Windows). Categoría y tipo dependientes OK; ubicaciones en orden natural; color con aviso al escribir uno que no está en la lista; Listas y Tipos protegidas, con selección y copia permitidas; carga masiva de 2 Activos sin aviso de hojas ignoradas.
- Observación (21/11/2026): al pegar valores en una celda con lista, Excel no valida (por ejemplo, pegar tipos de artículo en la columna Categoría). Es normal en Excel: la API vuelve a validar todo al subir el archivo y rechaza la fila.
- Fecha de adquisición en la plantilla. Hallazgo de Fernando (21/11/2026): la celda aceptaba cualquier cosa; un "20" quedaba como 20/01/1900 y la API lo habría aceptado. Excel de escritorio no trae selector de calendario en la celda (hacerlo requeriría ActiveX o macros, un .xlsm solo para Windows con avisos de seguridad). PROPUESTA (no es decisión, falta probarla en Excel): validación de fecha entre 01/01/1980 y hoy, con mensaje al seleccionar la celda y aviso de error que bloquea; y, porque pegar se salta la validación, la carga masiva rechaza fechas anteriores al 01/01/1980. El límite de 1980 es una propuesta y se puede cambiar (`FECHA_MINIMA`).

PEND-022 — Resguardos como pestañas dentro de Movimientos
Estado: PROPUESTA implementada (05/11/2026); falta que Fernando la acepte
Prioridad: BAJA

- Los resguardos por emitir y emitidos viven en /movimientos/resguardos/, como pestañas de Movimientos, y no como módulo nuevo del menú. Motivo: Consulta mantiene sus cuatro módulos (DEC-019) y puede ver y descargar los PDF.
- Solo el Administrador emite (DEC-001); el cliente oculta las casillas y el botón a Consulta, y rechaza el envío en el servidor.
- Observación: las altas manuales también generan una asignación pendiente de resguardo (primera entrega al resguardante). Lo decide la API.

PEND-024 — Lectura de la bitácora (RF-21)
Estado: IMPLEMENTADO Y PROBADO (11/11/2026). API: `GET /bitacora/` y `GET /bitacora/<num>/` (Adad, commit 49df2ed, contrato v14). Cliente: pantalla `/auditoria/`.
Prioridad: —

- API (Adad): solo Administrador (Consulta 403), solo lectura (405 a POST/PUT/PATCH/DELETE), paginada de 10, más reciente primero; filtros q, usuario, modulo, accion, fecha_desde, fecha_hasta y tabla_afectada con registro_id. Coincide con lo que se pidió.
- Cliente: tabla con fecha (hora de Tijuana), usuario, módulo, acción, registro, motivo y cambios (antes/después; en altas solo los valores). Filtros por búsqueda, módulo, acción, usuario y fechas. Enlaces a la ficha del artículo, al movimiento y al PDF del resguardo, e historial de un registro. Botón "Bitácora" en la ficha del artículo (solo Administrador).
- Probado: 25 pruebas automáticas nuevas (suite del cliente 269 OK) y recorrido en Chromium contra la API real con datos de prueba (listado, detalle de cambios, paginación, filtros por acción, módulo, usuario y fechas, error de fechas al revés, historial desde la ficha, enlaces, Consulta bloqueada, tamaño de celular).
- Ajustes tras la prueba manual (12/11/2026): el historial de un artículo se identifica con su marbete o folio interno y su descripción (antes mostraba el número interno); los campos de fecha no aceptan días posteriores a hoy (ni en el calendario ni por URL); al iniciar sesión se entra al Dashboard en lugar de Artículos.
- Nota: un movimiento es un registro nuevo, por eso en el módulo Movimientos todo aparece como "Alta"; su efecto sobre el artículo (ubicación, resguardante, estado) se registra como "Modificación" en el módulo Artículos, con el motivo del movimiento. Hoy ninguna operación registra "Baja lógica".
- Detalles a tener en cuenta: la lista de módulos del filtro está fija en el cliente (`auditoria/views.py`, MODULOS) porque la API no la publica; si se agrega un módulo nuevo hay que añadirlo. Las bajas lógicas (DELETE) hoy no se registran en ninguna parte, pero el filtro ya las contempla. Los registros de carga masiva (`lote-<huella>`) no tienen enlace porque no hay ficha de lote.
- Mejora 30/11/2026 (DEC-025): la bitácora muestra nombres en vez de códigos e ids (API `*_legible` y `registro_texto`, cliente con etiquetas y fechas locales). Probado: 12 pruebas nuevas de la API (suite 375, solo falla la conocida de SQLite) y 6 del cliente (suite 349 OK), más recorrido en Chrome contra la API real. La búsqueda `q` también encuentra por nombre (5 pruebas más).

PEND-025 — Escáner de QR y búsqueda rápida (RF-19, RF-20, RF-23)
Estado: IMPLEMENTADO Y PROBADO en el cliente (08/11/2026); la lectura por foto se confirmó en un celular real (19/11/2026); falta la cámara en vivo, que depende de HTTPS (PEND-028)
Prioridad: MEDIA

- Objetivo (confirmado): consulta rápida de un artículo, abriendo su ficha completa desde el celular. No incluye toma de inventario por escaneo.
- Hecho: el QR codifica solo `IC:<num>` (num = clave primaria del artículo), sin URL ni dominio (DEC-005). Código en `client/equipos/qr.py`; la imagen se genera en `qr_equipo` (`equipos/views.py`).
- Hecho: escáner en `/articulos/escanear/` (cámara, foto del QR o búsqueda por código) con la librería `html5-qrcode` 2.3.8 guardada en `client/static/vendor/html5-qrcode/` (sin CDN). El navegador envía el texto leído a `/articulos/escanear/resolver/`, que valida el formato, confirma el artículo con la API y redirige a la ficha. Un código ajeno o con URL se rechaza sin consultar la API. Disponible para Administrador y Consulta.
- Hecho: buscador rápido en el Dashboard (RF-23) y botón "Escanear QR" en el Dashboard y en el listado de artículos.
- Probado: pruebas automáticas del cliente (244 OK) y recorrido en navegador real contra la API (Chromium): foto de QR válido abre la ficha; QR con URL, texto ajeno y artículo inexistente muestran mensaje claro; cámara simulada lee el QR y abre la ficha; sin cámara muestra mensaje y deja la foto y la búsqueda; pantalla sin desborde en tamaño de celular.
- Prueba con celular real (15/11/2026, Fernando): la cámara en vivo no está disponible por HTTP (esperado). Al fotografiar con el celular la imagen del QR abierta en la laptop, la lectura fallaba, incluso con la cámara nativa del celular. Con simulaciones de fotos difíciles (visor oscuro, QR chico, ángulo, reflejo y trama de pantalla) el QR anterior (200 px, margen de 2 módulos) fallaba y el nuevo se leía. Ajuste: imagen más grande (14 px por módulo, unos 400 px), margen de 4 módulos (estándar) y corrección de errores Q; pista de uso en la pantalla del escáner. Falta repetir la prueba con el celular real y con un QR impreso.
- Prueba del 19/11/2026 (iPhone, foto tomada a la pantalla de la laptop con el QR ya agrandado): seguía sin leerse. Causa probable, sin confirmar: las fotos del celular son de 12 a 48 megapíxeles y el lector falla con ellas; además el aviso de error salía arriba, fuera de la vista. Ajuste: la foto se reduce antes de leerla (con reintentos con margen blanco y, al final, la imagen original), botones separados "Tomar foto" y "Elegir imagen", y el aviso junto a esos botones. Probado con 281 pruebas automáticas y en navegador con una foto simulada de 24 MP. Confirmado por Fernando con el celular real (19/11/2026): al tomar la foto del QR, lo lee.
- NO probado: la cámara en vivo en un celular real (exige HTTPS) y otros navegadores de celular (por ejemplo Chrome Android). La cámara en vivo exige HTTPS o localhost; sin HTTPS el botón de cámara se desactiva y queda la foto del QR (funciona por HTTP).
- Pendiente de decisión: cómo dar HTTPS en el despliegue; ver PEND-028. HTTPS también protege las contraseñas en tránsito.
- Si en el futuro se imprimen etiquetas, usar solo el formato `IC:<num>`. Hasta el 08/11/2026 no se han impreso etiquetas.

PEND-023 — Carga masiva: folio obligatorio
Estado: SIN DECIDIR
Prioridad: MEDIA

- Propuesta de Fernando: que la Contadora deba traer folio en toda fila. Hoy los folios faltantes se asignan con confirmación (DEC-010, DEC-017). Forzarlo cambiaría esas decisiones; en el Excel de referencia faltan 420 de 12,464 filas de Enseres. Decisión de negocio, a consultar con la Contadora.

PEND-026 — Levantamiento de inventario (verificación física)
Estado: PROPUESTA (sugerida por el asesor empresarial el 11/11/2026; falta validar con la Contadora y con Adad)
Prioridad: ALTA (ampliación del software; no es parte del alcance académico aprobado)

Objetivo: poder buscar y contar cada bien físicamente y dejar constancia de que ya se inventarió, con fecha, por levantamiento (anual, mensual o por área). Un solo módulo sirve para cualquier periodo; cada levantamiento tiene nombre y fechas.

Diseño mínimo propuesto (esquema nuevo, no es decisión):

- LEVANTAMIENTO: id, nombre (por ejemplo "Inventario 2026"), fecha_inicio, fecha_cierre (vacía mientras está abierto), estado (ABIERTO o CERRADO), usuario creador. Solo uno abierto a la vez.
- VERIFICACION: id, levantamiento (FK), artículo (FK), fecha y hora, usuario (FK), observación opcional. Única por levantamiento y artículo. Un artículo pendiente es el que no tiene verificación en el levantamiento abierto.
- Verificar un bien no es un movimiento: no cambia ubicación ni resguardante (DEC-006). Se registra en BITACORA, también al crear o cerrar el levantamiento y al desmarcar una verificación mientras el levantamiento siga abierto.
- Los pendientes no pasan solos a No localizado. Al cerrar, el Administrador decide y usa el REUB existente (DEC-012). Un bien hallado en otro lugar se corrige con REUB y luego se verifica.
- Fuera de la primera versión: registrar en el momento un bien sobrante (no existe en el sistema), varias personas verificando con asignación de áreas, y "marcar todo" (riesgoso con unos 15 mil artículos).

Endpoints propuestos (por confirmar con Adad; el contrato final va en CONTRATO_API):

- GET y POST /levantamientos/ (listar y abrir uno; solo Administrador abre).
- GET /levantamientos/<id>/ con resumen: total, verificados, pendientes y avance por ubicación.
- POST /levantamientos/<id>/cerrar/.
- POST /levantamientos/<id>/verificar/ con el artículo (por id) o varios (lista); respuesta con cuántos se marcaron y cuáles ya estaban.
- DELETE /levantamientos/<id>/verificaciones/<articulo>/ para desmarcar (mientras esté abierto).
- GET /articulos/ acepta ?inventariado=si|no y ?levantamiento=<id>; y cada artículo devuelve la fecha de su verificación en el levantamiento abierto (o el último cerrado, a decidir).
- Exportar el avance o los pendientes a Excel (se reutiliza excel.py).

Cliente propuesto:

- Menú Operación: "Inventario físico" (solo Administrador), con levantamientos y la pantalla de verificación; marcar por escáner de QR (ya existe, PEND-025) o por casillas.
- Lista de Artículos: columna con la fecha de verificación y filtro Todos, Inventariados y Pendientes, combinable con ubicación y resguardante.
- Consulta (DEC-019) ve la columna y el avance en Artículos, Dashboard o Reportes, pero no abre la pantalla de levantamiento.
- Dashboard: porcentaje inventariado del levantamiento abierto.

Preguntas para la Contadora: ¿cada cuánto hacen el levantamiento y cómo lo hacen hoy (por salón)? ¿Qué hacen con un bien hallado en otro lugar, con uno que no aparece y con uno sin etiqueta? ¿Un bien Obsoleto también se verifica? ¿Quieren registrar bienes sobrantes en el momento?
Impacto si se aprueba: DER, diccionario, SQL y migraciones, RF nuevos (ampliación), tesina (DER y anexos), pruebas.

PEND-027 — Fotografía en la ficha del artículo
Estado: IMPLEMENTADO Y PROBADO (26/11/2026), ver DEC-026. La foto quedó en la base de datos, no en una carpeta; la propuesta de abajo se conserva como historial. Pendiente opcional: subirla al registrar el artículo.
Prioridad: —

- Una foto por artículo, opcional. Se puede adjuntar al dar de alta manualmente y después desde la ficha. En la carga masiva no hay foto: se agrega luego desde la ficha. Cambiarla queda en BITACORA.
- Formatos JPG, PNG y WebP; tamaño máximo (propuesta: 5 MB); reducir a unos 1200 px al subirla (Pillow ya está instalado por el QR).
- Almacenamiento: carpeta del servidor fuera del repositorio (`media/` ya está en .gitignore; el repositorio es público desde el 11/11/2026, ninguna foto debe subirse a GitHub). Incluir la carpeta en los respaldos, porque no está en la base de datos.
- Entrega de la imagen: el navegador no puede mandar el token de la API en una etiqueta de imagen. Propuesta: el cliente pide la imagen a la API con el token y se la entrega al navegador (vista proxy), para que no quede abierta sin sesión.
- Subida con formulario multipart; en el celular el formulario puede abrir la cámara directamente.
- Permisos: el Administrador adjunta y cambia; Consulta solo ve.
- Primera versión: una foto por artículo; varias fotos quedan fuera.
  Impacto si se aprueba: modelo y migración (campo de imagen), API de subida y lectura, cliente (alta, ficha), pruebas, DER y diccionario.

PEND-028 — Despliegue en un servidor local del plantel
Avance 30/11/2026 (DEC-027): sistema operativo decidido (Windows 10/11, equipo dedicado con internet); configuración de producción lista y probada (variables de entorno, DEBUG apagado, API solo JSON, WhiteNoise, waitress, MariaDB con usuario propio y max_allowed_packet=16M, respaldo y restauración con mariadb-dump probados). Falta: ensayo de instalación limpia en la PC de Fernando, servicios de Windows (NSSM o Programador de tareas), respaldo programado de la base y de la carpeta de resguardos, guía de instalación, IP fija y decisión de HTTPS. La sugerencia a Adad sobre la interfaz navegable de DRF ya se hizo (DEC-027).
Estado: RESPUESTA DEL ASESOR (19/11/2026); falta confirmarla con el área de Informática. No es decisión.
Prioridad: ALTA (la estadía termina el 26/11/2026)

- Respuestas del asesor empresarial a las preguntas de Fernando: el sistema se usará solo dentro del plantel, sobre la red administrativa, que cubre todo el plantel; no ve necesario un dominio porque no se expondrá a internet (si Informática lo considera necesario, no hay inconveniente, es solo una sugerencia); y se alojaría en un servidor local, no en la nube, por el poco uso esperado (unos 3 usuarios principales).
- Consecuencia para el escáner de QR (PEND-025): la cámara en vivo exige HTTPS o localhost; "Tomar foto" y "Elegir imagen" funcionan por HTTP (probado). Opciones, sin decidir: (1) sin HTTPS, solo con foto; (2) certificado propio, gratis, instalado en cada equipo que escanee; (3) dominio de pago con certificado Let's Encrypt apuntando a la IP interna (unos 10 a 15 USD al año, precio aproximado sin verificar). Fernando prefiere lo gratuito y lo presentará a Informática con las opciones.
- Por confirmar con Informática: sistema operativo del servidor, IP fija, que los equipos y celulares que escanean estén en la red administrativa, que el servidor se alcance desde ambos edificios, y quién da mantenimiento después del 26/11/2026 (entregar manual de uso y de mantenimiento).
- Lista mínima para el servidor (propuesta): Python 3.12.x; MariaDB como servicio, no XAMPP, con usuario propio y contraseña (hoy es root sin contraseña); DEBUG apagado y SECRET_KEY fuera del repositorio; ALLOWED_HOSTS con la IP del servidor; API solo en 127.0.0.1 y solo el cliente accesible desde la red; servidor de aplicaciones en lugar de runserver, con servicios que arranquen solos; archivos estáticos (`collectstatic`); respaldos diarios de inventacore_db en otro equipo, con una restauración probada; migraciones primero api/ y luego client/; base limpia con catálogos iniciales (DEC-022) y los 3 usuarios ADMINISTRADOR.
- La API usa MariaDB (`inventacore_db`); el cliente usa su propia base SQLite (PEND-011).
- Sugerencia para Adad (opcional): desactivar en producción la interfaz navegable de DRF.

PEND-029 — Etiqueta imprimible del QR (marbete)
Estado: PARCIAL — formato A implementado y probado en papel (DEC-023); solo quedan diferidos los formatos B y C
Prioridad: MEDIA

- Hecho (24/11/2026): formato A (réplica de la etiqueta del CONALEP + QR `IC:<núm>`), impresión desde la ficha y por lote desde el listado, y logos. Ver DEC-023.
- Prueba en papel (24/11/2026): Fernando imprimió 10 marbetes de prueba en la hoja de etiquetas que usa la institución, pegó dos en bienes y el QR se leyó con el celular. Midió la etiqueta física: 10 × 5 cm; las medidas del sistema (101.6 × 50.8 mm, 2 × 5) coinciden en la práctica y no se cambiaron.
- Diferido: formato B (compacta, 60 × 30 mm) y formato C (solo QR, 20 × 20 mm), para bienes pequeños. Requieren una hoja de etiquetas distinta y sus medidas; cada formato nuevo se acomoda a una sola hoja ya medida.
- El marbete de los Activos (SAACG.NET) es un dato oficial que el sistema no genera; Comodatos y Enseres usan el folio interno (DEC-010). No lleva cuenta contable (RF-26). Imprimir y pegar las etiquetas corresponde a la institución (DEC-005).
- Posible mejora, no decidida: el resguardante sale como nombre de pila primero y la etiqueta física lo trae con apellidos primero; igualarlo requiere campos separados en la API (decisión con Adad).

## Para la Contadora o la institución

PEND-007 — Personal que deja la institución
Prioridad: MEDIA

- El cambio de resguardante se hace con REUB y resguardo nuevo (DEC-007).
- Sin respuesta: si aparece un bien No localizado cuyo último resguardante está inactivo, ¿a quién se asigna al recuperarlo?

PEND-017 — Acta de hechos en la reposición
Prioridad: BAJA

- ¿Se quiere guardar en el sistema el número o archivo del acta de hechos, o basta con el motivo del REUB?

## Verificaciones y avances

PEND-011 — Revisión del repositorio (01/11/2026)

- Frontend: login real, rol real y pantallas de catálogos y personal conectadas a la API (01/11/2026). Artículos (la URL pasó de /equipos/ a /articulos/, con redirección), movimientos y carga masiva conectados (04/11/2026). Resguardos (pestañas dentro de Movimientos), Dashboard y Reportes con Excel conectados a la API y unidos a main (05/11/2026). Suite del cliente: 180 pruebas OK. Usuarios y Roles y Perfil conectados el 08/11/2026 (PEND-019). Escáner de QR y buscador rápido implementados el 08/11/2026 (PEND-025, sin prueba en celular real); Bitácora conectada el 11/11/2026 (PEND-024).
- Nombre de la Contadora en settings.py: confirmado como Lic. Jania Elizabeth Cardenas Vela (04/11/2026); moverlo a variable de entorno es opcional (repositorio privado).
- SECRET_KEY y usuario root sin contraseña en settings.py: aceptable en desarrollo, mover a variables de entorno antes de desplegar.
- Corregido (verificado el 21/11/2026 en `client/client/settings.py`): client/ usa su propia base SQLite (`db.sqlite3`) y ya no apunta a inventacore_db; solo api/ usa MariaDB.

PEND-012 — Avances de Adad

- 05/11/2026: publicados resguardos (pendientes, emitir, listar y PDF), dashboard, reportes de inventario, por resguardante e historial con Excel, y carga masiva con avisos. Quedan sin publicar el escáner de QR y la lectura de la bitácora.

- 03/11/2026: publicados artículos (listar, ficha, alta, corrección con motivo, historial por artículo) y movimientos (listar, ficha, crear REUB, REPA y RETE); módulo de usuarios; sin BAJA ni AUTB. Reglas propias de Adad por confirmar: REPA y RETE van en pareja (no hay RETE sin REPA abierta). Sin publicar: dashboard, reportes, resguardos en PDF, escáner de QR, exportación y carga masiva.

- 29/10/2026: usuarios, login con token de 24 h, permisos, personal, catálogos, modelos de artículo, movimiento y bitácora, folios, pruebas. Aún no hay endpoints de artículos ni de movimientos.

PEND-018 — Cotejo de la transcripción de la reunión con la Contadora

- Fernando la compartirá para verificar que el resumen coincide.

- 01/11/2026: publicados categorias, tipos-articulo, ubicaciones, departamentos y personal (CRUD sin DELETE, baja lógica con `activo`, motivo obligatorio, código automático) y, de solo lectura, origenes, estados-operativos, estados-registro y tipos-movimiento. También existen usuarios, auth/yo y auth/cambiar-password. Sin publicar: artículos, movimientos, resguardos, lectura de bitácora y reportes.

PEND-019 — Pantallas del cliente con API ya publicada
Estado: CERRADO el 08/11/2026 en el cliente (pruebas automáticas y recorrido contra la API real).

- Usuarios y Roles (/cuentas/): listado con búsqueda y filtros por rol y estado, alta de cuenta (empleado activo sin cuenta, usuario, rol y contraseña inicial), cambio de rol con motivo, activar y desactivar con motivo, y restablecer la contraseña de otra persona con motivo (RF-02). Solo Administrador.
- Regla propia del cliente (no viene de un RF): una cuenta no se cambia el rol, no se desactiva ni se restablece la contraseña a sí misma desde esta pantalla, porque la API cierra las sesiones de la cuenta que cambia. Su contraseña la cambia desde Perfil.
- Perfil (/cuentas/perfil/), para cualquier rol: nombre, usuario y rol, y cambio de contraseña. Al cambiarla la API cierra todas las sesiones y se vuelve a iniciar sesión. No hay un RF explícito de perfil: el contenido es el que publica la API.
- Cambios de API necesarios: ninguno.

PEND-020 — Deuda técnica menor del cliente
Prioridad: BAJA

- client/utils.py: TAM_PAGINA=10 está atado al PAGE_SIZE de la API.
- catalogos.css repite estilos de equipos; unificar después.
- personal/views.py (listado_personal) ya no se usa.
- La ventana de confirmación (JavaScript) solo se probó a mano, sin prueba automática de interfaz.
- Para Adad (opcional): departamentos no filtra por `?activo=`. Si se quiere cerrar también en la API la lectura de catálogos y personal para Consulta, hay que separar permisos de lectura, porque los filtros de equipos hoy los necesitan.

## Tesina y documentos

- Actualizar RF/RNF, DER y diccionario solo en lo que cambió (DEC-001 a DEC-018), derivando DER y diccionario del esquema final.
- RF nuevos por redactar: carga masiva y exportación a Excel (ampliación, no alcance de la tesina).
- Renombrar EQUIPO a ARTICULO en DER y diccionario.
- Tesina: decidir si dice MySQL o MariaDB (en desarrollo XAMPP trae MariaDB y Django la detecta sola), corregir 5.14 y Kanban.
- INVENTARIO_ESTADO_ACTUAL.md: dos columnas, alcance de la tesina y alcance del software.
- Evidencia de pruebas de resguardos, dashboard y reportes (05/11/2026): capturas, PDF RES-0001 de ejemplo y las pruebas automáticas del cliente (`python manage.py test`). Guardarlas para la tesina.
- Evidencia de pruebas de catálogos y personal: pruebas automáticas del cliente (`python manage.py test catalogos`) y pruebas manuales del 01/11/2026 con capturas y registros de bitácora. Guardar las capturas.

PEND-029 — Carga del inventario de la Contadora con equivalencias (DEC-028)
Prioridad: ALTA. Estado: implementado el 01/12/2026; falta revisar y cargar.

- Fernando revisa `InventaCore_Equivalencias_para_revisar.xlsx` (45 ubicaciones y 210 tipos propuestos). Con lo que apruebe se regenera `equivalencias_iniciales.csv`. El CSV actual trae las propuestas tal como están.
- Antes de la primera carga real: dar de alta al personal resguardante (11 personas en el inventario de Tijuana II; "MEZA DOMIGUEZ THANIA" probablemente es Domínguez: el sistema la sugiere, no la elige sola).
- Textos que el sistema le preguntará a la Contadora (no tienen propuesta): SALONES, SALONES 15 Y 16, EN SU CAJA, EDIFICIO 2 PLANTAS, "*", FREIRE.
- Por decidir: en Enseres, el número de serie trae códigos que se repiten (56112101 en 99 filas, 56112103, 56112100…); parecen claves de catálogo, no series. Hoy se rechazan como "Repetido" (la serie es única en la base). Opciones: dejarlo así y que se corrijan en el Excel, o tomar como vacía una serie que se repite en el archivo (con aviso).
- "NO LOCALIZADO" con una ubicación real sigue siendo error (DEC-012: va con "Sin ubicar"). 2 activos.
- Prueba con su inventario de Tijuana II (01/12/2026, base de prueba): primera mitad 1 914 filas → 1 888 válidas; segunda mitad 762 → 498 (las demás por las series repetidas). El archivo de Fernando (306 activos) pasó de 0 a 296 válidas.
- Manual de usuario: explicar el paso Equivalencias y el orden (personal, ubicaciones y catálogos primero).
