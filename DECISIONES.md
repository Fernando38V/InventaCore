# DECISIONES — InventaCore

Última actualización: 30/11/2026
Aquí solo van decisiones que Fernando aprobó. Las propuestas y dudas van en PENDIENTES.md.
Fuente de las decisiones DEC-017 a DEC-019 y de los cambios del 01/11/2026: reunión con la Contadora (29/10/2026) y confirmaciones de Fernando (29/10 y 01/11/2026).

## DEC-001 — Roles del sistema

Estado: CONFIRMADA (25/10/2026)
Decisión: Dos roles, ADMINISTRADOR y CONSULTA. La Contadora y los jefes usan rol ADMINISTRADOR (incluye administrar usuarios). No hay rol Contadora ni Gestor.
ADMINISTRADOR: todo, incluida la bitácora. CONSULTA: dashboard, consultas, historial, resguardos y reportes PDF; no modifica nada ni ve la bitácora.
Los permisos se validan en el backend; ?rol= del frontend es solo simulación.
Impacto: RF-01, 02, 03, 08, 21; RNF-02; ROL; USUARIO; API; frontend; pruebas de permisos.
Implementación: backend de Adad (usuarios, login con token, permisos). Frontend: login real, rol real en sesión, menú y bloqueo por rol implementados (01/11/2026, ver DEC-019).

## DEC-002 — Clasificación del inventario y nombre de la entidad

Estado: CONFIRMADA (nombre ARTICULO confirmado 01/11/2026)
Decisión: CATEGORIA 1:M TIPO_ARTICULO 1:M ARTICULO. La entidad que antes se llamaba EQUIPO se llama ARTICULO (tabla `articulo`). ARTICULO tiene FK solo a TIPO_ARTICULO; la categoría se obtiene por esa relación. La clasificación es independiente de ORIGEN. No se guarda número de cuenta contable. Categorías y tipos arrancan vacíos y se dan de alta desde el sistema.
La tesina conserva "equipo electrónico" como alcance aprobado (DEC-009).
Impacto: RF-04, 05, 09, 22; DER; diccionario; alta, filtros, carga masiva.

## DEC-003 — Ubicación y resguardante obligatorios

Estado: CONFIRMADA
Decisión: Todo ARTICULO tiene ubicación y resguardante desde el alta (también en la carga masiva). `articulo.ubicacion` y `articulo.resguardante` son FK NOT NULL. No hay borradores ni personas ficticias "Sin asignar". El resguardante es una persona real de PERSONAL; para nuevas asignaciones debe estar activa. El historial de PERSONAL se conserva aunque la persona deje de estar activa.

## DEC-004 — Bitácora de auditoría

Estado: CONFIRMADA
Decisión: BITACORA la escribe Django desde los servicios del backend, sin triggers ni procedimientos almacenados. Cada operación crítica actualiza ARTICULO, crea MOVIMIENTO y escribe BITACORA en una sola transacción. Toda modificación exige motivo.
Implementación: iniciada por Adad (BitacoraMixin, servicio registrar).

## DEC-005 — QR con identificador permanente

Estado: CONFIRMADA
Decisión: El QR contiene un identificador técnico basado en la PK de ARTICULO, sin URL ni dominio (reconfirmado por Fernando el 08/11/2026: un QR pegado en un bien, leído con una cámara cualquiera, no debe llevar al sistema ni mostrar su dirección; solo el escáner de InventaCore, con sesión iniciada, lo interpreta). No hay entidad QR ni se guarda la imagen. Todo artículo tiene QR, sin importar si entró por alta manual o por carga masiva. La lectura se hace con un escáner dentro de InventaCore (usuario autenticado). Imprimir y pegar las etiquetas corresponde a la institución, no al proyecto. Formato implementado el 08/11/2026: `IC:<num>`.
Impacto: RF-19, 20, 23; frontend; API.

## DEC-006 — Movimientos del inventario

Estado: CONFIRMADA (actualizada 01/11/2026: se elimina BAJA)
Decisión: Cuatro tipos internos: ALTA, REUB, REPA, RETE. Ya no existe el tipo BAJA.
ALTA se registra automáticamente al crear un artículo, por alta manual o por carga masiva (no es opción manual). El formulario "Nuevo movimiento" tiene tres opciones: Reubicación y/o cambio de resguardante, Envío a reparación y Retorno de reparación.
REUB cambia solo ubicación, solo resguardante o ambos en una operación. Lo que no cambia se conserva (campo vacío no es NULL). No se permiten movimientos sin cambio efectivo.
El ALTA es incorporación al sistema, no entrega física.
Contexto: la institución hoy no registra salidas, retornos ni reubicaciones; el módulo de movimientos busca corregir eso.

## DEC-007 — Resguardos individuales y consolidados

Estado: CONFIRMADA EN LO FUNCIONAL (actualizada 01/11/2026)
Decisión: Los resguardos se generan bajo demanda para uno o varios artículos del mismo resguardante; el resguardante firma un solo documento con todos los artículos listados. El PDF emitido se conserva sin cambios y se reimprime sin folio ni movimiento nuevos. Generar el PDF no equivale a que esté firmado. Sin firma digital.
Firmas: dos, la de la Contadora (responsable de seguimiento) y la del resguardante o nuevo resguardante, para los tres orígenes (Activo, Comodato y Enser). Se elimina "Monto revalúo". No hay segundo formato: el sistema propone un diseño propio, más limpio que el actual, con el listado de artículos resguardados. El contenido sigue la estructura del formato institucional (encabezado, nombre del resguardante, tabla de artículos con número de inventario, descripción, marca, modelo, serie y costo, número de bienes, leyenda de responsabilidad y las dos firmas), sin la columna "Monto revalúo". El nombre completo de la Contadora que firma como responsable de seguimiento es un dato del sistema (configuración), no una tabla. Diseño relacional en DEC-016.
El cambio de resguardante (incluido cuando alguien deja la institución) se hace con REUB y se documenta con este mismo resguardo.
No se genera comprobante en altas históricas de bienes no localizados ni en la carga masiva.
Implementación: resguardos emitidos, consultados y descargados en PDF desde la API de Adad y el cliente (05/11/2026, ver DEC-016 y PEND-022).
Actualización (24/11/2026): el diseño del PDF deja de ser propio y replica el formato de la Contadora; ver DEC-024.

## DEC-008 — Estados de registro

Estado: CONFIRMADA
Decisión: Registrado, Pendiente y Donado. Donado tiene prioridad. Si no es donado: con fecha y costo de adquisición completos es Registrado; si falta alguno, Pendiente. El sistema siempre lo calcula, también en la carga masiva: la plantilla solo trae la columna "¿Donado?" (Sí/No), nunca el estado de registro. La fecha de adquisición puede capturarse o corregirse después desde la ficha, y el estado se recalcula. Si un Administrador corrige un Donado por error, queda en BITACORA y se recalcula.
El costo de un bien Donado es opcional (DEC-021).

## DEC-009 — Alcance del software y de la tesina

Estado: CONFIRMADA (contexto actualizado 01/11/2026)
Decisión: El software administra inventario general. La tesina conserva título, objetivos y alcance aprobados (equipo electrónico del Departamento de Informática). La ampliación (inventario general, carga masiva y exportación a Excel) se documenta como mejora adicional, separando lo implementado de lo evaluado.
Contexto: la Contadora usará el sistema como alternativa sin dejar Excel. Por acuerdo con el asesor empresarial, el sistema se adapta a la forma en que ella trabaja. El equipo del proyecto no carga el inventario institucional: entrega la plantilla y la institución la llena y la carga.

## DEC-010 — Identificadores por origen y folio

Estado: CONFIRMADA (actualizada 01/11/2026)
Decisión:

- Activos usan marbete oficial, sin folio interno. No se puede registrar un Activo sin marbete oficial (ni manual ni por carga).
- Comodatos y Enseres usan folio interno. En el alta manual lo genera el sistema, no editable: 02143MMYY-NNN (MMYY = mes y año de registro en el sistema, NNN consecutivo mensual desde 001). Comodatos y Enseres comparten el consecutivo mensual.
- El sistema valida el límite de 999 por mes y muestra un mensaje claro si se alcanza.
- En la carga masiva se respeta el folio o marbete que ya tiene el bien, aunque tenga otro formato (por ejemplo 10 dígitos antes del guion). Así las etiquetas físicas no cambian. El consecutivo generado solo se usa en altas manuales nuevas, y nunca puede repetir un identificador existente.
- El marbete de un Activo puede corregirse con operación autorizada y auditada, sin cambiar la identidad del registro ni su QR. Número de serie opcional.

## DEC-011 — Campos obligatorios y opcionales de ARTICULO

Estado: CONFIRMADA (actualizada 27/10/2026, ratificada por la Contadora 29/10/2026)
Decisión: Obligatorios: tipo de artículo, origen, identificador, ubicación, resguardante, estado operativo, color y descripción. Pueden ser NULL: marca, modelo, número de serie, fecha de adquisición y costo. La fecha de adquisición se puede capturar o cambiar después. La interfaz muestra "Sin especificar"; no se guardan textos como S/M o S/S.

## DEC-012 — Estado operativo, No localizado y reposición

Estado: CONFIRMADA (actualizada 01/11/2026)
Decisión: Tres estados: Útil, Obsoleto y No localizado. Se eliminan "Autorizado para baja" (AUTB) y la baja como movimiento.

- Obsoleto equivale a lo que la institución llama baja: artículos que ya no sirven ni se usan. La Contadora los reporta a la dirección estatal, que hace el proceso de baja. El registro nunca se borra. Regresar de Obsoleto a Útil es excepcional y solo con corrección auditada.
- "No localizado" existe como estado y como ubicación (UBI-NOLOC) y se sincronizan en ambos sentidos, validado en frontend y backend. NOLOC y UBI-NOLOC son valores protegidos.
- Un artículo No localizado no puede pasar a Obsoleto.
- La pérdida y la recuperación se registran con REUB. Al recuperar se elige la ubicación real y se reconfirma el estado.
- Reposición: el resguardante es responsable de reponer el bien. El bien que lo repone toma el mismo registro (mismo marbete o folio, mismo QR e historial). Se registra un REUB de UBI-NOLOC a la ubicación real con motivo "Reposición" y se corrigen desde la ficha los datos del bien nuevo (marca, modelo, serie, color, descripción), con registro en BITACORA. La institución levanta un acta de hechos fuera del sistema.
- Se permite el alta histórica de un bien no localizado, conservando su último resguardante conocido.

## DEC-013 — Edición de la ficha

Estado: CONFIRMADA (actualizada 01/11/2026)
Decisión: Ubicación y resguardante solo cambian por MOVIMIENTO. Marca, modelo, serie, color, descripción, fecha de adquisición y costo de adquisición se corrigen desde la ficha con motivo y registro en BITACORA, solo por el Administrador. Al cambiar la fecha o el costo, el estado de registro se recalcula (DEC-008); en un bien Donado el costo también se puede capturar o corregir (DEC-021). Así un artículo Pendiente por falta de costo puede pasar a Registrado (confirmado 03/11/2026). El cambio a Obsoleto se hace desde la ficha con motivo obligatorio y BITACORA, sin movimiento (Obsoleto es un estado, no un lugar); la ubicación y el resguardante se conservan. Un artículo puede darse de alta ya como Obsoleto. No localizado y reparación siguen sus propias reglas.

## DEC-014 — DEPARTAMENTO y UBICACION

Estado: CONFIRMADA
Decisión: Son entidades distintas. DEPARTAMENTO es la unidad organizativa de PERSONAL; UBICACION es el espacio físico del bien. No hay entidad EDIFICIO ni relación obligatoria entre ambas. La ubicación del bien y el departamento del resguardante no tienen que coincidir.

## DEC-015 — Catálogos ampliables

Estado: CONFIRMADA
Decisión: Los usuarios autorizados amplían categorías, tipos de artículo y ubicaciones sin tocar código. El sistema genera los códigos de catálogo; el usuario no los escribe.

## DEC-016 — Resguardo: PK y atributo requiere_resguardo

Estado: CONFIRMADA (diseño aceptado por Fernando el 03/11/2026; implementado en API y cliente el 05/11/2026)
Decisión: RESGUARDO usa folio como PK. MOVIMIENTO.requiere_resguardo (booleano, lo fija el sistema al crear el movimiento) indica qué asignaciones deben documentarse. No existe TIPO_MOVIMIENTO.genera_resguardo.
Diseño mínimo: RESGUARDO (folio PK, fecha de emisión, resguardante, usuario emisor, ruta del PDF única, hash del PDF) y RESGUARDO_DETALLE (num PK, resguardo, movimiento único, para que una asignación no se documente dos veces). Se elimina la relación 1:1 entre MOVIMIENTO y RESGUARDO. El PDF se genera con reportlab, se guarda en una carpeta del servidor sin sobrescribir y la reimpresión entrega el archivo original.

## DEC-017 — Carga masiva desde plantilla de Excel

Estado: CONFIRMADA EN LO FUNCIONAL (29/10 y 01/11/2026); diseño técnico en PEND-013
Decisión:

- El sistema genera una plantilla de Excel. La Contadora pasa ahí su inventario existente y la sube al sistema. El equipo del proyecto no carga los datos.
- Antes de la primera carga deben existir en el sistema las categorías, los tipos, las ubicaciones y el personal.
- La plantilla tiene una hoja por origen (Activos, Comodatos y Enseres); el origen lo define la hoja, no una columna. Las columnas de catálogo (tipo, ubicación, resguardante, estado operativo, ¿Donado?) traen listas desplegables generadas desde los catálogos, para evitar variantes de escritura. El sistema vuelve a validar todo al subir el archivo.
- Antes de guardar, el sistema muestra una vista previa con las filas válidas y las filas con error y su motivo. Al confirmar, solo entran las filas válidas.
- Un identificador (marbete o folio) que ya existe en el sistema se rechaza como duplicado. Lo mismo el número de serie, que es único cuando viene capturado, dentro del archivo y contra la base. Subir de nuevo el mismo archivo se detecta por su huella (sha256).
- Un Comodato o Enser sin folio recibe uno nuevo del consecutivo mensual compartido (DEC-010). Antes de guardar, la vista previa avisa cuántos folios se asignarán y exige marcar una casilla de confirmación; el resultado lista los folios asignados (04/11/2026).
- Un texto como S/S, S/M, N/A o un guion en marca, modelo o serie se toma como vacío y no se guarda (DEC-011); la vista previa lo avisa sin bloquear la fila (04/11/2026).
- Cada artículo cargado genera su ALTA automática con motivo "Carga masiva" (archivo y fecha), sin resguardo pendiente.
- El estado de registro lo calcula el sistema (DEC-008).
- Orden de carga de los inventarios por año (23, 24, 25 y 26): primero el más reciente (2026) y después los anteriores, que solo agregan los bienes que no aparecen en los más recientes.
  Prueba prevista: además del alta manual, probar la carga masiva y el comportamiento del sistema con muchos registros.

## DEC-018 — Exportación a Excel

Estado: CONFIRMADA (01/11/2026)
Decisión: El sistema exporta el inventario a Excel para que la Contadora lo envíe a la dirección estatal. Columnas: identificador (marbete o folio), categoría, tipo, marca, modelo, serie, color, descripción, origen, ubicación, resguardante, estado operativo, fecha y costo de adquisición, y estado de registro (calculado, solo de salida). Sin cuenta contable.

## DEC-019 — Módulos visibles por rol

Estado: CONFIRMADA (01/11/2026)
Decisión: El rol CONSULTA solo accede a Dashboard, Artículos, Movimientos y Reportes, y a su perfil. Personal, Catálogos, Bitácora y Usuarios y Roles son solo del ADMINISTRADOR: Consulta no los ve en el menú ni los abre escribiendo la URL.

- Precisa DEC-001: la consulta de ubicaciones y empleados (RF-13 y RF-15) es solo para el Administrador.
- Cliente: el menú se arma según el rol y `usuarios/middleware.py` redirige a Consulta al dashboard si intenta entrar a una sección de administración.
- API: la lectura (GET) de catálogos y personal sigue permitida a CONSULTA porque los filtros y el detalle de equipos y movimientos la necesitan. La escritura sigue siendo solo del Administrador y la API responde 403 aunque el cliente falle.
  Impacto: RF-13, RF-15, RNF-02; frontend; pruebas de permisos.
  Implementación: cliente listo y probado (01/11/2026).

## DEC-020 — Dashboard y reportes mínimos

Estado: CONFIRMADA (03/11/2026)
Decisión: Alcance mínimo para construir.

- Dashboard: totales por estado operativo, estado de registro y ubicación; artículos Pendientes de datos; últimos movimientos.
- Reportes: inventario filtrable (por ubicación, resguardante y estado), artículos de un resguardante, historial de un artículo y la exportación a Excel (DEC-018).
- Implementación: API de Adad (`/dashboard/` y `/reportes/`, con `?formato=xlsx`) y cliente conectado y probado contra la API real (05/11/2026).

## DEC-021 — Costo en bienes donados

Estado: CONFIRMADA (04/11/2026, a partir de lo que indicó la Contadora)
Decisión: El costo de adquisición de un bien Donado es opcional: ni se exige ni se bloquea. La Contadora lo captura cuando se lo piden y lo determina ella. Si se deja en blanco queda vacío (NULL), no 0; si se captura, se guarda. El estado de registro de un Donado sigue siendo Donado (DEC-008) tenga o no costo.

- Se aplica en el alta manual, en la corrección desde la ficha (DEC-013, con motivo y BITACORA) y en la carga masiva.
- Implementado: la API lo acepta (04/11/2026) y el cliente ya no lo bloquea en el alta ni en la corrección. Probado: un Donado con costo 850.00 se guardó y siguió como Donado.
- Se descarta un valor 0 por defecto: un 0 afirma que el bien costó cero, que no es lo mismo que no tener el dato, y entra en sumas y reportes.
  Impacto: RF de alta y de corrección; frontend (quitar el bloqueo); pruebas.

## DEC-022 — Catálogos iniciales, colores sugeridos, orden de ubicaciones y color de Donado

Estado: CONFIRMADA (21/11/2026; Fernando aprobó los cambios y los probó en el sistema y en Excel de Windows)
Decisión:

- El sistema arranca con una base limpia y catálogos iniciales del CONALEP Tijuana II (9 categorías, 43 tipos de artículo y 83 ubicaciones, según los CSV del 21/11/2026) que se cargan con `python manage.py cargar_catalogos_iniciales` desde `api/catalogos/datos/`. El comando es idempotente (omite lo que ya existe por nombre, no modifica ni desactiva nada, tiene `--simular`) y los códigos los genera el sistema (DEC-015). Los departamentos quedan fuera hasta definir cuáles y cuántos son.
- Color sigue siendo texto libre, obligatorio y de máximo 25 caracteres (DEC-011). El alta, la corrección y la plantilla ofrecen 32 colores sugeridos sin bloquear otros: el cliente con una lista de sugerencias (constante `COLORES_SUGERIDOS` en `client/client/inventario.py`, con una prueba que la compara con el CSV) y la plantilla con una lista que avisa, pero deja continuar.
- Las ubicaciones se muestran en orden natural (Salón 1, 2, 3… 10, 11) en los desplegables del cliente y en la lista de la plantilla, sin cambiar códigos ni nombres.
- Donado se muestra en violeta en todo el sistema (listado, ficha, dashboard y alta). El tono lo define la API (`TONO_REGISTRO`, `'DON': 'violeta'`), una sola fuente.
- Plantilla de carga masiva: las hojas Listas y Tipos quedan visibles como consulta y protegidas contra edición, sin contraseña; se puede seleccionar y copiar. Reemplaza el "ocultar" de PEND-021 y de DEC-017.
  Impacto: `api/` (plantilla, serializador y comando) y `client/`; pruebas; contrato de la API (nota del 21/11/2026).

## DEC-023 — Marbete imprimible (formato A) e impresión por lote

Estado: CONFIRMADA (24/11/2026; Fernando lo revisó en pantalla y en el PDF de impresión, y leyó el QR con un celular)
Decisión:

- El marbete replica la etiqueta física del CONALEP (encabezado institucional, logos de la SE / Gobierno de Baja California y de CONALEP) y agrega el QR `IC:<núm>` (DEC-005). Hoja carta de 10 etiquetas de 4 × 2 pulgadas (2 × 5). Es la variante A de PEND-029.
- Renglones, de arriba abajo: marbete o folio interno (identificador); número de serie, solo si el artículo lo tiene; nombre del bien; resguardante. El nombre del bien es el **tipo de artículo**, igual que en las etiquetas físicas ("MONITOR"); en el Excel de la Contadora esa información está en la columna "Descripción".
- La descripción del artículo (notas y observaciones, DEC-011) **no se imprime**. Marca, modelo, color, ubicación y costo tampoco. La línea extra de los lockers (56101520) no va porque no existe en el modelo.
- Se imprime desde la ficha (un artículo, con "Lugar en la hoja" para reutilizar una hoja a medias) y desde el listado: casillas de selección que se conservan al cambiar de página, buscar o filtrar (en esa pestaña del navegador) y el botón "Imprimir marbetes". La primera hoja empieza en el lugar elegido y las demás en el 1. Tope de 50 etiquetas por impresión (una consulta a la API por artículo).
- Todo es del cliente: no cambia `api/`, el modelo ni los endpoints. Todos los roles, incluido Consulta, pueden imprimir.
- Los formatos B (compacta, 60 × 30 mm) y C (solo QR, 20 × 20 mm) quedan diferidos hasta contar con una hoja de etiquetas para bienes pequeños y sus medidas (PEND-029).
  Impacto: `client/` (vista, plantillas, `equipos/marbete.py`, logos en `static/img/marbete/`); pruebas.

## DEC-024 — Formato del resguardo como el de la Contadora y lista de resguardos por emitir

Estado: CONFIRMADA (24/11/2026; Fernando lo pidió tras mostrar el sistema a su jefe, que aprobó el resguardo funcional y estas mejoras)
Decisión:

- El PDF del resguardo replica el formato "Resguardo de Bienes" que usaba la Contadora, adaptado al sistema: logo de CONALEP Baja California, encabezado institucional, NOMBRE, ÁREA (departamento y plantel) y FECHA en blanco para llenarse al firmar (generar el PDF no es firmarlo, DEC-007), la declaración del formato, la tabla con encabezado en verde institucional y renglones alternos en verde claro, número de bienes, leyenda de reporte de cambios y las dos firmas. Sin "Monto revalúo".
- Columnas: No., Número de inventario, Descripción, Marca, Modelo, Número de serie y Costo. La columna Descripción lleva el **tipo de artículo** (como en el formato de la Contadora y en el marbete, DEC-023); la descripción del artículo (notas) no se imprime. Marca y modelo vacíos se imprimen "S/M" y serie vacía "S/S", como en el formato de la Contadora.
- Se quita el número de empleado: el formato de la Contadora no lo trae y el nombre identifica al resguardante.
- La lista "Resguardos por emitir" (`GET /resguardos/pendientes/`) solo ofrece asignaciones vigentes: el artículo sigue a cargo de esa persona y no tiene una asignación posterior. Antes ofrecía asignaciones de artículos que ya habían pasado a otra persona, que la emisión rechazaba ("ya no está a cargo de este resguardante"). La emisión también rechaza el mismo artículo dos veces en un resguardo.
- Los resguardos ya emitidos no cambian: el PDF guardado se conserva tal cual (hash, DEC-007); solo los nuevos salen con el formato nuevo.
  Impacto: `api/movimientos/` (`resguardos.py`, `resguardo_pdf.py`, logo en `recursos/`); pruebas. Cambio hecho por Fernando en `api/`; Adad lo revisa y prueba.

## DEC-025 — Bitácora con valores legibles (nombres en vez de códigos)

Estado: CONFIRMADA (30/11/2026; Fernando notó que la bitácora mostraba códigos, por ejemplo usuario "1" o ubicación "UBI-OFI", y confundía al leerla)
Decisión:

- Lo guardado en la bitácora no cambia (sigue siendo inmutable, RNF-06): ids y códigos tal como están en la base.
- La API traduce solo al mostrar: `GET /bitacora/` y `GET /bitacora/<num>/` agregan `valor_anterior_legible`, `valor_nuevo_legible` y `registro_texto`. Las llaves foráneas salen con su nombre y el código entre paréntesis (Personal "Nombre (E001)", Usuario "Nombre (usuario)", Artículo "Tipo (marbete o folio)", catálogos "Nombre (código)", movimientos y resguardos por su folio). El campo `foto` se muestra como "Sin foto" o "Con foto (huella …)". Si un registro ya no se encuentra, se deja el valor original. Los campos `valor_anterior` y `valor_nuevo` se conservan sin cambios.
- Se resuelve con una consulta por tabla y por página, no una por fila.
- El cliente muestra los valores legibles, etiquetas de campo con acentos (por ejemplo "Tipo de artículo") y las fechas con hora en hora local; si la API no manda los valores legibles, muestra los guardados.
- Se muestra el nombre **actual** del registro, no el que tenía al momento del cambio.
- La búsqueda `q` también encuentra por nombre: la palabra se traduce a los códigos e ids cuyo nombre la contiene (catálogos, ubicaciones, departamentos, roles, empleados, usuarios y tipo de artículo) y se buscan esos valores en lo guardado. Si una palabra coincide con más de 100 registros de una tabla, esa tabla no se traduce (la búsqueda normal sigue).
- No se guarda el nombre que tenía el registro en el momento del cambio: haría falta cambiar lo que se escribe en la bitácora y solo aplicaría a registros nuevos. Como el código va entre paréntesis y los catálogos no se borran, se considera suficiente.
  Impacto: `api/auditoria/` (`legible.py`, `serializers.py`, `busqueda.py`, `views.py`), contrato v16; `client/auditoria/` (`views.py`, `listado.html`); pruebas. Cambio hecho por Fernando en `api/` (Adad ya no participa); sin migraciones.

## DEC-026 — Foto del artículo guardada en la base de datos

Estado: CONFIRMADA (26/11/2026; API de Adad en la rama `foto-articulo-blob`, interfaz de Fernando; probada por Fernando con una foto de celular)
Decisión:

- Una foto por artículo, opcional, guardada en la base de datos (tabla `articulo_foto`, LONGBLOB, con tipo MIME, hash SHA-256 y fecha). Sustituye la propuesta de PEND-027 de guardarla en una carpeta: así entra sola en el respaldo de la base.
- API: `GET`, `POST` y `DELETE` en `/articulos/<num>/foto/` (DELETE con formulario, no JSON); `tiene_foto` en el listado y la ficha. Acepta JPG, PNG y WebP revisados por contenido, máximo 5 MB; corrige la orientación, quita metadatos y la reduce a 1200 px en JPEG. La misma foto dos veces se rechaza.
- Motivo opcional en la primera foto y obligatorio al cambiarla o quitarla; la bitácora guarda solo una huella de 12 caracteres, nunca la imagen.
- Cliente: tarjeta "Foto del artículo" en la ficha, con ampliar, agregar, cambiar y quitar; el navegador reduce la imagen a 1600 px antes de enviarla y el cliente la entrega sin caché. Administrador escribe; Consulta solo ve.
- Requiere `max_allowed_packet` de al menos 8 MB en MariaDB (se usa 16 MB, DEC-027). Las fotos hacen más pesado el respaldo de la base.
- Fuera de alcance por ahora: subir la foto al registrar el artículo y varias fotos por artículo.
  Impacto: `api/articulos/` (modelo, migración 0004, `fotos.py`), contrato v15, `InventaCore_db.sql`; `client/equipos/` (`views_foto.py`, ficha, `_modal_foto.html`), `client/api.py`. Ampliación del software, fuera del alcance académico de la tesina.

## DEC-027 — Configuración de producción en el servidor del plantel

Estado: CONFIRMADA (30/11/2026; Fernando decide Windows 10/11 en un equipo dedicado con internet e instalación normal; Docker queda como alternativa documentada para después)
Decisión:

- Un solo `settings.py` por proyecto. Sin variables de entorno se comporta como en desarrollo; con `INVENTACORE_ENTORNO=produccion` exige las variables y no arranca si falta alguna (`DJANGO_SECRET_KEY`, `DB_NAME`, `DB_USER`, `DB_PASSWORD`, `CONTADORA_NOMBRE` en la API; `DJANGO_SECRET_KEY` y `DJANGO_ALLOWED_HOSTS` en el cliente). En producción `DEBUG` siempre es False y la base no puede usar `root`.
- El nombre de la Contadora sale del código y se lee de `CONTADORA_NOMBRE`.
- La API responde solo JSON en producción (sin la interfaz navegable de DRF) y escucha en 127.0.0.1; solo el cliente se abre a la red.
- La carpeta de los PDF de resguardo se puede poner fuera del código con `INVENTACORE_RESGUARDOS_DIR`. Los PDF no están en la base: el respaldo debe incluir la base **y** esa carpeta.
- Servidor de aplicaciones: waitress (API en 127.0.0.1:8000, cliente en 0.0.0.0:8001), como servicio de Windows. Archivos estáticos con WhiteNoise, después de `collectstatic`; sin servidor web al frente mientras no haya HTTPS. `requirements-prod.txt` agrega waitress y WhiteNoise.
- MariaDB instalado aparte (no XAMPP), base `inventacore_db` en utf8mb4, usuario propio con permisos solo sobre esa base y `max_allowed_packet=16M`. Respaldo con `mariadb-dump --single-transaction --hex-blob`.
- Primer administrador con `python manage.py crear_admin_inicial` y catálogos con `python manage.py cargar_catalogos_iniciales`.
- `check --deploy` deja 4 avisos, todos de HTTPS (HSTS, redirección, cookies seguras); se aceptan mientras no se decida HTTPS (PEND-028).
  Impacto: `api/api/settings.py`, `client/client/settings.py`, `api/movimientos/resguardos.py`, `.gitignore`, `requirements-prod.txt`; pruebas `api/api/test_settings_produccion.py`. Parches 01 y 02 preparados el 23/11/2026 en el chat de despliegue; este cierra lo que faltaba. Probado con MariaDB 10.11 y waitress en modo producción.


## DEC-028 — Equivalencias en la carga masiva (inventario de la Contadora)

Estado: CONFIRMADA (01/12/2026, Fernando; "AUT PARA BAJA" = Obsoleto lo acordó Fernando con la Contadora)
Contexto: al pegar 306 activos del inventario real de la Contadora en la plantilla, las 306 filas salieron con error: el inventario usa otras categorías (las 12 partidas contables), escribe las ubicaciones de varias formas ("BODEGA CANCHAS", "OFICINA INFORMATICA"), los resguardantes en otro orden y con espacios dobles, "AUT PARA BAJA", y no trae descripción (y 1 021 enseres no traen color).
Decisión:

- Solo se carga con la plantilla del sistema (la Contadora copia y pega sus columnas). No se acepta su Excel original directamente.
- Tabla nueva `equivalencia` (campo, texto, texto normalizado, valor, activo, usuario, fecha). Si un texto de Tipo de artículo, Ubicación, Resguardante o Estado operativo no coincide con el catálogo, se busca su equivalencia. Lo que siga sin reconocerse se pregunta en un paso nuevo, **Equivalencias**, antes de la vista previa: una vez por texto (no por fila), con hasta tres sugerencias; solo se deja elegida la sugerencia cuya escritura es muy parecida (≥ 0.86), para no tomar "Caja" por "CASETA". Lo confirmado se guarda y la siguiente carga ya lo reconoce. "Decidir después" no guarda nada y la fila queda con error.
- Desde ese paso se puede crear una ubicación o un tipo de artículo nuevo (con su categoría), con el mismo serializador y la misma bitácora que Catálogos (motivo "Creado desde la carga masiva"). El personal **no** se crea desde la carga.
- Las equivalencias se consultan y corrigen en Catálogos › Equivalencias (cambiar el valor o desactivarla, siempre con motivo y bitácora). No se borran. Cambiar una equivalencia no modifica artículos ya cargados.
- La categoría sale del tipo: si la columna Categoría viene vacía o con un texto que no es del sistema (su "nombre de la cuenta"), se usa la del tipo, sin aviso. Si es una categoría del sistema distinta a la del tipo, sigue siendo error.
- Si "Tipo de artículo" viene vacío, se usa el texto de "Descripción" para reconocer el tipo.
- Descripción vacía (o "-") → se guarda el texto del tipo tal como vino. Color vacío → se guarda "Sin especificar" (aviso). Esto es solo en la carga masiva: el alta manual y la base siguen exigiendo color y descripción (DEC-011 no cambia).
- Color: se unifica con la lista sugerida ("BLANCA" → "Blanco", "NEGRO-BEIGE" → "Negro / Beige"). Un color que no está en la lista se guarda como viene.
- Resguardante: además del número de empleado, se reconoce el nombre completo en cualquier orden y sin importar espacios extra, si no hay dos empleados con el mismo nombre.
- "AUT PARA BAJA" y "Autorizado para baja" → Obsoleto, desde la migración (en toda instalación).
- Marcadores de vacío nuevos en marca, modelo y serie: "SS", "SM", "SN", "S/MOD", "SIN SERIE", "SIN MARCA", "SIN MODELO", "*".
- Costo con más de dos decimales (331.4394, 884.0016 de Excel) → se redondea a centavos, con aviso.
- Equivalencias iniciales: `catalogos/datos/equivalencias_iniciales.csv` (lo carga `cargar_catalogos_iniciales`; idempotente, nunca cambia una existente; el destino va por nombre). Salen del Excel de catálogos definitivos del 20/11 y de propuestas revisadas por Fernando.
  Impacto: `api/catalogos/models.py` (Equivalencia), migración `catalogos/0008_equivalencia`, `catalogos/equivalencias.py`, `catalogos/serializers.py`, `catalogos/views.py`, `catalogos/urls.py`, `catalogos/management/commands/cargar_catalogos_iniciales.py`, `catalogos/datos/equivalencias_iniciales.csv`, `articulos/carga_masiva.py`, `articulos/views_carga.py`, `articulos/urls.py`, `auditoria/legible.py`; cliente `equipos/views_carga.py`, `equipos/urls.py`, plantillas de carga masiva, `catalogos/views_equivalencias.py`, `catalogos/urls.py`, `catalogos/views.py` (pestaña), `auditoria/views.py`; `InventaCore_db.sql`. Contrato v17. Pruebas `api/api/test_api_equivalencias.py` y `client/equipos/tests_equivalencias.py`. Es una ampliación del software; no cambia el alcance de la tesina.

## DEC-029 — Número de serie repetible y marca igual a la serie

Estado: CONFIRMADA (01/12/2026, Fernando)
Contexto: en los Enseres de la Contadora la misma serie se repite en todo un lote (56112101 en 99 "Sillas para visitante"); exigir corregir cientos de filas no tiene sentido y perdería el dato. En sus Activos la columna MARCA trae el número de serie (314 de 385), y algunas series son listas de direcciones MAC de más de 50 caracteres.
Decisión:

- El número de serie deja de ser único (cambia DEC-017 en ese punto; RF-09 y RF-23 no exigían unicidad). Lo que identifica a un artículo sigue siendo el marbete o el folio, que siguen siendo únicos.
- Una serie repetida no bloquea: se avisa. En el alta y en la corrección desde la ficha la API responde `avisos.num_serie` ("Esta serie también la tiene el artículo X") y el cliente lo muestra como advertencia. En la carga masiva: "Esta serie se repite en N filas del archivo" o "Esta serie ya la tiene otro artículo del sistema".
- El número de serie admite hasta 150 caracteres (antes 50) y lleva índice para la búsqueda.
- Carga masiva: si la marca es igual al número de serie (sin importar mayúsculas), la marca se guarda vacía con aviso; la serie se conserva.
- En el paso Equivalencias, un texto sin sugerencias explica que no existe en el sistema y qué hacer (elegir de la lista o crearlo; en personal, darlo de alta).
  Impacto: `api/articulos/models.py` y migración `articulos/0005_serie_no_unica`, `articulos/serializers.py`, `articulos/servicios.py`, `articulos/views.py`, `articulos/carga_masiva.py`; cliente `equipos/views.py`, `registrar.html`, `_equivalencias_carga.html`, `carga_masiva.html`; `InventaCore_db.sql`; contrato v18. Pruebas en `test_api_equivalencias.py`, `test_api_carga_masiva.py`, `test_api_articulos_movimientos.py`, `equipos/tests.py` y `equipos/tests_equivalencias.py`.
