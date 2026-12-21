# Plan 002 · Expediente, documentos del paciente e IA

Diseño de `spec.md`. Lo que aquí es elección de esta spec y no sale de `IDEA.md` está marcado **[propuesta]**; lo legal o de proveedores que no se pudo comprobar, **[sin verificar]**. Sesión, permisos, liga con token y RLS vienen de la spec 001 y de los ADR 0002 y 0003.

## Design
Cuatro piezas, cada una con su servicio y sus pruebas:

1. **Nota clínica** (`app/services/consultas.py`, QRX-015). Máquina de estados `borrador → firmada` (o `borrador → descartada`). El borrador lleva `version` para control optimista. Firmar calcula la huella SHA-256 de una serialización canónica de las secciones y fija `firmada_en` con el `Reloj`. La inmutabilidad se aplica dos veces: el servicio responde 409 y un disparador de PostgreSQL rechaza `UPDATE`/`DELETE` de filas firmadas y de adendas. Se descartó «solo en el servicio» porque un endpoint futuro o un script podría saltárselo, y el principio 7 de `PROJECT.md` no admite excepción. El IMC lo calcula una función pura con `Decimal`.
2. **Receta** (`app/services/recetas.py`, QRX-017). `POST /api/recetas` valida y emite en un paso (estados `emitida` y `cancelada`). Guarda una copia de los datos del médico y del paciente; el PDF se genera de esa copia con `app/services/pdf.py`. No importa nada de IA (test de arquitectura).
3. **Documentos y archivos** (`app/services/documentos.py`, `app/services/almacenamiento.py`, QRX-019). Flujo de una subida: límite de tamaño al leer → detección de tipo por contenido → (imagen) recodificar sin metadatos → guardar con clave aleatoria en almacenamiento privado → fila `archivos` + `documentos` (`por revisar`) → escaneo → evento `documento.recibido`. La entrega es siempre por URL firmada de vida corta con cabeceras de aislamiento (ADR 0004). El estado de revisión (`por revisar`/`confirmado`/`rechazado`) es de la persona; el de escaneo (`pendiente`/`limpio`/`infectado`) es técnico y va en otra columna, para no cambiar el «por revisar» que fija `IDEA.md` §4.
4. **IA** (`app/services/proveedores_ia.py`, QRX-016; lo reutiliza QRX-020). Tres interfaces, cada una con un Fake con estado (ADR 0005): `Transcriptor` (audio → texto), `ModeloDeTexto` (transcripción → `PropuestaNota`) y `ModeloDeVision` (imagen → `PropuestaFiscal` o `PropuestaPoliza`). Un único punto de entrada, `proponer(funcion, entrada, schema)`, hace siempre lo mismo: comprobar que la IA está habilitada y hay consentimiento (P4) → llamar con tiempo máximo → validar contra el schema estricto → filtros deterministas (D5, D6, E4) → registrar en la bitácora de IA → devolver la propuesta. Nada fuera de este punto llama a un proveedor.

**Por qué la propuesta vive aparte de la nota.** Alternativa descartada: escribir la salida del modelo en el borrador y dejar que el médico corrija. Es más simple, pero un campo inventado quedaría en la nota si el médico no lo nota, y no se podría medir «aceptada / editada / descartada». Con la propuesta aparte, lo que no se acepta nunca llega al expediente.

**Por qué filtros deterministas además del schema.** El schema garantiza forma, no verdad. Los signos vitales y los diagnósticos se comprueban contra la transcripción (extractivo): si el número o el diagnóstico no fue dicho, se quita. Es la defensa medible de «campos inventados = 0» (`IDEA.md` §5). Los textos libres (observaciones, plan) no se pueden comprobar así: se muestran junto a la transcripción para que el médico compare. Riesgo aceptado y escrito abajo.

**Qué recibe el modelo.** Instrucciones fijas del sistema (versionadas en el repo, sin datos) y, aparte y delimitado, el contenido: la transcripción o la imagen. Sin nombre ni id del paciente, sin otras notas, sin herramientas, sin acceso a red ni a la base. La respuesta se pide como salida estructurada y se valida de todos modos.

**PDF hacia el modelo con visión [propuesta].** Un PDF se convierte a imágenes de página en un proceso aparte con límite de páginas, memoria y tiempo; al modelo y a la vista previa solo llegan imágenes. El PDF original solo se entrega como descarga.

## Data and migrations
QRX-015 a QRX-020 **no** tienen `migrations/` ni `app/models/` en sus Paths: son de QRX-007. La migración inicial de QRX-007 debe incluir lo siguiente. Todas las tablas llevan `consultorio_id`, RLS y llaves foráneas compuestas (ADR 0003). Ninguna tiene campos de dinero.

| Tabla | Campos | Reglas |
|---|---|---|
| `consultas` | paciente_id, medico_id, cita_id (opcional), estado (`borrador`/`firmada`/`descartada`), version, ta_sistolica, ta_diastolica, fc, fr, temperatura, spo2, peso_kg, talla_cm, imc (numéricos exactos, no float), observaciones, exploracion, diagnosticos (lista de texto), plan, firmada_en, firmada_por, huella_sha256, creada_en | Disparador: si `estado = 'firmada'`, rechaza `UPDATE` y `DELETE`. `CHECK`: firmada ⇔ firmada_en, firmada_por y huella no nulos |
| `adendas` | consulta_id, autor_id, texto, creada_en | Solo `INSERT`: disparador rechaza `UPDATE` y `DELETE`; la consulta debe estar firmada |
| `recetas` | folio, consulta_id, paciente_id, medico_id, estado (`emitida`/`cancelada`), emitida_en, cancelada_en, motivo_cancelacion, copia_emisor (JSON: nombre, domicilio, cédula, institución), copia_paciente (JSON: nombre) | Única `(consultorio_id, folio)`; folio de un contador por consultorio |
| `receta_medicamentos` | receta_id, orden, generico, presentacion, dosis, via, frecuencia, duracion | Los seis campos `NOT NULL` y no vacíos |
| `recetas_frecuentes` | medico_id, nombre, medicamentos (JSON con los seis campos) | Única `(consultorio_id, medico_id, nombre)` |
| `archivos` | clave_almacen (aleatoria, única), tamano_bytes, tipo_detectado, sha256, nombre_original (solo metadato), escaneo (`pendiente`/`limpio`/`infectado`), escaneado_en, borrado_en, creado_en | La clave nunca sale por la API |
| `documentos` | paciente_id, archivo_id, tipo (`poliza`/`constancia_fiscal`/`identificacion`/`estudio`/`consentimiento`/`otro`), direccion (`enviado`/`recibido`), estado (`por revisar`/`confirmado`/`rechazado`), canal (`liga`/`consultorio`), liga_id (opcional), revisado_por, revisado_en, motivo_rechazo, creado_en | — |
| `audios_dictado` | consulta_id, archivo_id, estado (`procesado`/`pendiente de reintento`/`borrado`), creado_en | — |
| `avisos_privacidad` | version (entero creciente), texto, finalidades (JSON: clave, texto, obligatoria), vigente_desde | Solo `INSERT` (disparador rechaza `UPDATE`/`DELETE`); única `(consultorio_id, version)`. Vigente = versión más alta |
| `consentimientos` | secuencia (creciente por consultorio), tipo (`otorgamiento`/`revocacion`), paciente_id o solicitud_id, aviso_id (nulo en revocación), decisiones (JSON por finalidad tocada: `atencion`, `ia_terceros` → aceptada/negada; en revocación siempre negada), medio (`formulario`/`liga`/`presencial`), liga_id (opcional, única: una liga registra una sola vez), evidencia_documento_id (opcional), registrado_en, registrado_por (nulo si lo hizo el paciente) | Solo `INSERT`: disparador rechaza `UPDATE` y `DELETE`; **no hay columna `revocado_en`**. Estado de una finalidad = registro de mayor secuencia del paciente que la toca; sin registros, negada. La única actualización permitida es fijar `paciente_id` una vez en un registro de solicitud (P2c) |
| `solicitudes_ia` | funcion (`dictado_nota`/`extraccion_documento`), usuario_id, recurso_tipo, recurso_id, proveedor, modelo, version_instrucciones, estado_tecnico (`ok`/`invalida`/`fallo_proveedor`), entrada_sha256, transcripcion (opcional), sugerencia (JSON), resultado (`aceptada`/`editada`/`descartada`, nulo mientras nadie resuelve), resultado_por_campo (JSON), creada_en, resuelta_en, resuelta_por, cerrada_por_solicitud_id (la propuesta posterior que la reemplazó) | Solo agregar; lo único que se completa una vez es el resultado. Contiene datos de salud: nunca va a logs |
| `consultorios` (agregar) | ia_habilitada (falso por omisión), domicilio | — |
| `ligas_documentos` | (spec 001) + archivos_recibidos | — |

Diferencia con `IDEA.md` §6 y QRX-011: `SolicitudIA` gana `estado_tecnico` y admite `resultado` nulo, porque una propuesta inválida o aún sin resolver también debe quedar registrada. `signos_vitales` se guarda en columnas, no en JSON, para validar rangos en la base; en la API sigue siendo el objeto `signos_vitales{ta, fc, fr, temp, spo2, peso, talla, imc}`.

Migraciones posteriores: solo aditivas (expand → migrate → contract) y reversibles. Los disparadores de inmutabilidad no se quitan en un `downgrade` con datos reales.

## Contracts
Los que `IDEA.md` §4 fija van con `*`; los demás son **[propuesta]** y los cierra QRX-007 en `docs/contracts/api.md`.

| Endpoint | Quién | Entrada | Respuesta |
|---|---|---|---|
| `POST /api/consultas` | médico | paciente_id, cita_id | 201 borrador |
| `GET /api/consultas/{id}` | médico, asistente | — | nota con adendas · 404 |
| `PATCH /api/consultas/{id}` · `POST /api/consultas/{id}/descartar` | médico autor | secciones, version · — | 200 · 409 (firmada o versión vieja) · 422 |
| `POST /api/consultas/{id}/firmar`* | médico autor | — | 200 · 403 · 422 |
| `POST /api/consultas/{id}/adendas` | médico | texto | 201 · 403 · 409 (borrador) |
| `POST /api/consultas/{id}/dictado`* | médico autor | audio | 201 `{solicitud_ia_id, propuesta}` · 409 · 413 · 415 · 429 · 503 `{audio_id, audio_guardado: true}` |
| `POST /api/consultas/{id}/dictado/{audio_id}/reintentar` | médico autor | — | igual que el dictado |
| `POST /api/solicitudes-ia/{id}/resolver` | quien puede editar el destino: médico autor (dictado → Consulta); asistente (constancia → PerfilFiscal); médico o asistente (póliza → Paciente). No exige leer la bitácora (E10) | por campo: aceptada / editada (+valor) / descartada | 200 · 403 · 404 · 409 si ya está resuelta |
| `POST /api/recetas`* | médico | consulta_id, medicamentos[] | 201 con folio · 403 · 422 |
| `POST /api/recetas/{id}/cancelar` · `GET /api/recetas/{id}/pdf` | médico · médico, asistente | motivo · — | 200 |
| `GET` · `POST` · `DELETE /api/recetas-frecuentes` | médico (permiso de Receta) | nombre, medicamentos[] | 200 / 201 / 204 |
| `GET /api/ligas/{token}` | público | — | `{aviso: {version, texto}, finalidades: [{clave, texto, obligatoria}], tipos_permitidos}`; nada del paciente · 410 |
| `POST /api/ligas/{token}/documentos`* | público | archivo, tipo declarado, `aviso_version`, `finalidades[]` (debe incluir `atencion`; `ia_terceros` opcional) | 201 `{recibido: true}` · 410 · 413 · 415 · 422 · 429 |
| `GET` · `POST /api/pacientes/{id}/documentos` | médico, asistente | — · archivo, tipo | lista paginada / 201 |
| `POST /api/documentos/{id}/confirmar` · `/rechazar` | médico, asistente | tipo · motivo | 200 |
| `GET /api/documentos/{id}/url` | médico, asistente | — | 200 `{url, vence_en}` · 404 · 409 si el escaneo no es `limpio` |
| `POST /api/documentos/{id}/extraer`* | Documento (leer) + editar el destino: asistente para constancia fiscal; médico o asistente para póliza | — | 201 `{solicitud_ia_id, propuesta}` · 403 · 409 · 429 · 503 |
| `GET /api/pacientes/{id}/historial.pdf`* | médico, asistente | — | PDF (QRX-024) |
| `GET` · `POST /api/pacientes/{id}/consentimientos` | médico, asistente (fila Consentimiento) | — · `aviso_version`, `decisiones{atencion, ia_terceros}`, medio `presencial`, `evidencia_documento_id` | historial de registros + estado actual por finalidad / 201 · 422 |
| `POST /api/pacientes/{id}/consentimientos/revocar` | médico, asistente (fila Consentimiento, «E») | `finalidades[]` a revocar | 201 con el registro `revocacion` y el estado actual. Revoca por paciente y finalidad, nunca por id de consentimiento; revocar `atencion` revoca también `ia_terceros` y las ligas vigentes |
| `GET` · `POST /api/consultorio/aviso-privacidad` | leer: médico, asistente · crear versión: médico (Consultorio: editar) | texto, finalidades | 200 / 201 con versión nueva |

`GET /api/ligas/{token}` ya está en la lista cerrada de endpoints públicos de la spec 001 (L7, 668662c).

**Permisos y relación con la spec 001.** Cada endpoint declara `requiere(recurso, accion)` según la tabla «Permisos» de `spec.md`, que lee la matriz `docs/specs/001-acceso/permisos.md` sin cambiarla. `solicitudes_ia` es a la vez flujo de trabajo y registro de auditoría: crear y resolver una propuesta se autoriza por el recurso de destino; listar la bitácora de IA, por la fila «Bitácora / SolicitudIA: leer la auditoría» (solo médico). Los tres cambios que esta spec necesitaba en `permisos.md` (nota sobre SolicitudIA, fila «Consentimiento», fila «Aviso de privacidad») y `GET /api/ligas/{token}` como endpoint público (L7) ya están aplicados por su dueño en 668662c (rama `feat/qrx-002`, PR #1). Queda una sola dependencia de orden: ese PR debe integrarse antes de que QRX-009 implemente la matriz.

**Consentimiento como registro de solo agregar.** Alternativa descartada: una fila por consentimiento con `revocado_en` y la regla «vale el más reciente no revocado». Con dos otorgamientos (formulario y liga), revocar el segundo hacía valer otra vez el primero y los datos de salud volvían a salir al proveedor. Ahora otorgar y revocar son registros del mismo libro; el estado de cada finalidad lo decide el registro de mayor secuencia que la toca, así que una revocación nunca la deshace un otorgamiento más viejo, y reactivar exige un registro nuevo posterior (presencial o liga generada después). El mismo criterio se aplica a lo demás que tiene «vigente»: el aviso vigente es la versión más alta y las versiones no se borran; cada liga vence o se revoca por sí misma y registra consentimiento una sola vez; una propuesta de IA reemplazada queda cerrada y no se reabre.

**Archivos subidos (contrato de la spec 001, mensaje de QRX-002).** Ningún archivo subido se sirve en el origen de la aplicación sin aislar: solo por URL firmada de vida corta, en un origen aparte, con `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` y `Content-Security-Policy: sandbox` (U12–U14, ADR 0004). La vista previa dentro de la app usa solo imágenes generadas en el servidor, nunca el archivo original.

**Schemas de propuesta** (Pydantic, campos extra prohibidos, todo opcional, textos con longitud máxima):
- `PropuestaNota`: `signos_vitales{ta_sistolica, ta_diastolica, fc, fr, temp, spo2, peso, talla}`, `observaciones`, `exploracion`, `diagnosticos[]`, `plan`. Sin `imc`, sin firma, sin medicamentos, sin dinero.
- `PropuestaFiscal`: `rfc`, `razon_social`, `regimen`, `cp`.
- `PropuestaPoliza`: `aseguradora`, `numero_poliza`. Sin suma asegurada, deducible ni coaseguro.

**Interfaces con Fake** (QRX-016 y QRX-019 las crean; el Fake guarda lo recibido y permite programar respuesta, error y demora):
- `Almacenamiento`: `guardar(bytes) -> clave`, `abrir(clave)`, `borrar(clave)`. Fake: disco local (ADR 0004).
- `EscanerDeArchivos`: `escanear(clave) -> limpio | infectado`. Fake: programable; marca infectado el archivo de prueba estándar EICAR.
- `Transcriptor`, `ModeloDeTexto`, `ModeloDeVision` (ADR 0005). `Reloj` (QRX-001) para firmas, vencimientos y retención.

**Eventos** (catálogo de QRX-007): `documento.recibido {documento_id, paciente_id}`; el `NOTIFY` lleva solo `{consultorio_id, evento_id}` (spec 001). No hay evento con texto clínico.

**Bitácora** (QRX-011): `nota_firmada`, `adenda_creada`, `borrador_descartado`, `receta_emitida`, `receta_cancelada`, `receta_descargada`, `documento_recibido`, `documento_confirmado`, `documento_rechazado`, `archivo_infectado`, `documento_descargado`, `historial_descargado`, `consentimiento_otorgado`, `consentimiento_revocado`, con ids. Las sugerencias van por `registrar_ia`.

## Threat model (STRIDE)

### A. Subida y entrega de archivos
| Threat | Vector | Mitigation | Test |
|---|---|---|---|
| Spoofing | Alguien que no es el paciente usa una liga reenviada o adivinada; URL firmada copiada a otra persona; alguien llena el formulario público o reutiliza una liga vieja para volver a otorgar una finalidad revocada | Token de 256 bits, con vencimiento y revocable, ligado a un paciente (spec 001); la liga solo sube, no lee; todo lo subido queda `por revisar` hasta que una persona lo confirma; URL firmada de {vida url firmada}, emitida solo tras comprobar sesión y permiso; el formulario no cambia el estado de un paciente que ya tiene registros, una liga registra consentimiento una sola vez y revocar `atencion` revoca las ligas vigentes | `liga_vencida_rechaza_la_subida`, `liga_no_permite_leer_el_expediente`, `url_firmada_vencida_o_alterada_se_rechaza`, `formulario_no_cambia_el_estado_de_un_paciente_con_registros`, `liga_registra_consentimiento_una_sola_vez`, `liga_anterior_a_la_revocacion_no_reactiva_la_finalidad` |
| Tampering | Archivo con extensión o `Content-Type` falsos (HTML, SVG o ejecutable disfrazado de imagen); archivo políglota; nombre con `../`; alterar la URL firmada para pedir otro archivo; cambiar un archivo ya guardado | Tipo por contenido contra lista cerrada (PDF, JPEG, PNG); imágenes recodificadas; clave aleatoria generada en el servidor, el nombre del cliente es solo un metadato escapado; firma HMAC sobre archivo y vencimiento; SHA-256 guardado al recibir y comprobado al entregar | `rechaza_archivo_de_tipo_no_permitido`, `tipo_se_decide_por_contenido_no_por_extension`, `nombre_del_cliente_no_se_usa_como_ruta`, `url_firmada_vencida_o_alterada_se_rechaza` |
| Repudiation | El paciente niega haber subido o consentido; un usuario niega haber descargado o confirmado | Otorgamientos y revocaciones en un registro de solo agregar con versión del aviso, medio, fecha y secuencia; documento ligado a su liga; bitácora de solo agregar para recibir, confirmar, rechazar y descargar | `consentimiento_guarda_version_medio_y_fecha`, `descarga_de_documento_queda_en_bitacora` |
| Information disclosure | Depósito público o URL permanente; URL firmada en logs, historial o `Referer`; metadatos de la foto (ubicación); la liga revela nombre o documentos del paciente; archivo de otro consultorio por id; archivo activo (HTML, SVG, PDF con script) ejecutado en el origen de la app que roba la sesión | Almacenamiento privado sin acceso público; solo URL firmada de vida corta; URLs firmadas y tokens redactados en logs, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`; imágenes sin metadatos; respuestas de la liga sin datos; RLS y 404 para lo ajeno; entrega con `attachment`, `nosniff` y `CSP: sandbox` fuera del origen de la app; vista previa solo con imágenes generadas en el servidor; cifrado en reposo (ADR 0004) | `archivo_no_tiene_url_publica`, `descarga_lleva_cabeceras_de_aislamiento`, `imagen_se_guarda_sin_metadatos`, `liga_no_permite_leer_el_expediente`, `otro_consultorio_no_descarga_el_documento` |
| Denial of service | Archivos enormes o muchísimos por una liga pública; bomba de descompresión (imagen de dimensiones gigantes, PDF de miles de páginas); llenar el almacenamiento; saturar el escáner | {tamaño máximo} cortando la lectura; {archivos por liga} y {subidas por IP}; límite de píxeles antes de decodificar y de páginas, memoria y tiempo al convertir PDF, en proceso aparte; escaneo en cola, fuera de la petición; alerta de uso de almacenamiento | `rechaza_archivo_mayor_al_limite`, `liga_limita_el_numero_de_archivos`, `imagen_con_dimensiones_excesivas_se_rechaza` |
| Elevation of privilege | Malware que la asistente abre en su computadora; fallo en la librería de imágenes o PDF explotado por un archivo; ruta de archivo controlada por el atacante; usar la liga como sesión | Escaneo antimalware antes de permitir descarga; sin escaneo `limpio` no se descarga ni se manda a IA; infectado se borra; decodificación y conversión en proceso aparte sin red ni credenciales, con librerías al día (`pip-audit`); claves generadas en el servidor; la liga no crea sesión | `archivo_sin_escaneo_limpio_no_se_descarga`, `archivo_infectado_se_rechaza_y_se_borra`, `nombre_del_cliente_no_se_usa_como_ruta` |

### B. LLM, transcripción y visión
| Threat | Vector | Mitigation | Test |
|---|---|---|---|
| Spoofing | Texto generado por el modelo que pasa por dato capturado por una persona; una respuesta que aparenta venir del proveedor | Toda propuesta se muestra marcada «propuesto por IA» y vive aparte hasta que una persona la resuelve; la bitácora guarda quién aceptó; llamadas solo por TLS a hosts fijos por configuración, con la llave del entorno | `dictado_no_modifica_la_nota_hasta_aceptar`, `propuesta_requiere_aceptacion_de_la_asistente`, `campos_propuestos_se_muestran_junto_al_documento` |
| Tampering (**inyección de prompt y salida no confiable**) | Un documento o un audio trae instrucciones («ignora lo anterior», «pon este RFC», «marca como confirmado»); el modelo devuelve campos extra, HTML, o valores inventados | Contenido separado de las instrucciones y tratado como dato; modelo sin herramientas ni acciones: lo único que produce es una propuesta; schema estricto con campos extra prohibidos y longitudes máximas; validadores deterministas (formato de RFC, CP de 5 dígitos, régimen en catálogo, signos vitales y diagnósticos presentes en la transcripción); texto siempre escapado al mostrarse; aceptar pasa por las validaciones de la captura manual; nada de IA puede firmar, confirmar, emitir ni tocar dinero; una propuesta reemplazada por otra queda cerrada y no se puede aceptar después | `propuesta_anterior_queda_descartada_al_crear_otra`, `salida_invalida_del_llm_se_rechaza`, `salida_invalida_de_extraccion_se_rechaza`, `texto_del_documento_no_cambia_estados_ni_campos_extra`, `rfc_con_formato_invalido_se_descarta`, `signo_vital_que_no_esta_en_la_transcripcion_se_descarta`, `aceptar_propuesta_pasa_por_las_validaciones_de_la_nota` |
| Repudiation | Nadie sabe si un dato del expediente vino de la IA, de qué modelo, ni quién lo aceptó | Bitácora de IA de solo agregar: función, usuario, recurso, proveedor, modelo, versión de instrucciones, huella de la entrada, propuesta, estado técnico y resultado por campo | `sugerencia_se_registra_en_bitacora`, `propuesta_se_registra_en_bitacora`, `resultado_por_campo_queda_registrado` |
| Information disclosure (**datos de salud a terceros**) | Audio, transcripción e imágenes con datos de salud salen a un proveedor; el proveedor los conserva o entrena con ellos; propuestas o transcripciones en logs, trazas o mensajes de error; llave del proveedor filtrada; un consultorio recibe la propuesta de otro; tras revocar, un consentimiento anterior vuelve a valer y los datos salen otra vez; un reintento de audio guardado sale después de la revocación | Solo con IA habilitada y con `atencion` e `ia_terceros` aceptadas según el último registro de cada finalidad; la revocación es un registro por paciente que ningún otorgamiento anterior deshace; se comprueba en cada llamada y reintento; se envía lo mínimo, sin identificadores; proveedor elegido con los requisitos del ADR 0005 (sin entrenamiento con los datos, retención acotada, contrato de tratamiento); el aviso de privacidad nombra el procesamiento; logs y trazas solo con ids y tamaños; llaves solo en el entorno; `solicitudes_ia` bajo RLS | `sin_consentimiento_no_se_llama_al_proveedor_de_ia`, `revocar_no_revive_un_consentimiento_anterior`, `nuevo_otorgamiento_tras_revocar_vuelve_a_permitir_ia`, `reintento_de_audio_vuelve_a_comprobar_el_consentimiento`, `llamada_de_ia_no_lleva_identificadores_del_paciente`, `logs_no_contienen_datos_de_salud`, `otro_consultorio_no_ve_la_solicitud_de_ia` |
| Denial of service | Proveedor lento o caído bloquea la consulta; ráfaga de dictados o extracciones agota la cuota o dispara el costo; audio o documento enorme | Tiempo máximo y un solo reintento; modo degradado a captura manual con el audio guardado; límite de llamadas de IA por usuario y por consultorio **[propuesta: 30 por hora por usuario]**; límites de audio y de páginas antes de llamar; interruptor por entorno para apagar toda la IA | `falla_del_proveedor_guarda_el_audio_para_reintentar`, `falla_de_extraccion_permite_captura_manual`, `audio_no_permitido_se_rechaza_sin_llamar_al_proveedor`, `limite_de_llamadas_de_ia_por_usuario` |
| Elevation of privilege | La salida del modelo se usa como SQL, ruta, HTML o instrucción; la IA termina escribiendo un diagnóstico, una dosis o un monto; un asistente usa el dictado para escribir en la nota del médico | La salida nunca se ejecuta ni se interpola en consultas, rutas o plantillas sin escapar; schemas sin `imc`, medicamentos ni dinero; los módulos de receta, cargos, pagos, caja y trámites no importan `proveedores_ia` (test de arquitectura); el dictado exige ser el médico autor de un borrador; el IMC siempre se recalcula | `receta_no_importa_proveedores_de_ia`, `propuesta_de_poliza_no_tiene_montos`, `dictado_solo_en_borrador_del_autor`, `imc_enviado_por_el_cliente_se_ignora` |

**Riesgos que quedan**
- Los textos libres de la propuesta (observaciones, exploración, plan) pueden contener algo que el médico no dijo y que ningún filtro detecta; la defensa es la revisión del médico junto a la transcripción y la medición de «campos inventados» fuera de CI. Si el spike QRX-005 no llega a 0, el dictado no se habilita en producción.
- Un error de transcripción en un número («120/80» por «130/80») pasa el filtro extractivo porque el número sí está en la transcripción. Solo lo detecta el médico.
- El audio puede incluir el nombre del paciente si el médico lo dice; no se puede quitar antes de transcribir.
- Un archivo malicioso nuevo puede no ser detectado por el escáner; por eso además nunca se sirve en el origen de la app y la vista previa es una imagen.
- Una inyección de prompt puede lograr un campo válido pero falso (un RFC con formato correcto que no es el del documento): la asistente lo compara con el documento, que se muestra al lado.
- El cumplimiento del proveedor (no entrenar, retención) depende de su contrato; no se puede probar con un test.

**Condiciones de lanzamiento (antes del primer dato real)**
1. Preguntas legales de `spec.md` respondidas por una persona; aviso de privacidad redactado y aprobado.
2. ADR 0004 y 0005 aceptados, con proveedor y contrato elegidos.
3. `security-reviewer` sin hallazgos HIGH en QRX-019 y QRX-020; `/uak-secure`.
4. Medición de QRX-005 y QRX-006 reportada; `ia_habilitada` se enciende por consultorio solo después.

## Observability
- Logs estructurados con `request_id`, `usuario_id`, `consultorio_id`, id del recurso, función de IA, proveedor, estado técnico, duración y tamaño en bytes. Nunca texto clínico, transcripción, propuesta, nombre de archivo, token ni URL firmada.
- Métricas: notas firmadas; llamadas de IA por función y estado técnico; latencia por proveedor; proporción aceptada / editada / descartada; subidas aceptadas y rechazadas por motivo; tiempo de espera de escaneo; archivos infectados; bytes almacenados.
- Alertas: tasa de `fallo_proveedor` o `invalida` por encima de un umbral; cola de escaneo detenida; cualquier archivo infectado; pico de 429 en ligas.

## Rollout and rollback
- Nota manual, receta y subida de documentos: sin flag, son la base del flujo. Se prueban en staging con datos ficticios.
- IA: detrás de `ia_habilitada` por consultorio (apagada por omisión) y de un interruptor global por entorno. Promoción: las métricas de `IDEA.md` §5 medidas y aceptadas por el médico piloto, más las condiciones de lanzamiento.
- Rollback de IA: apagar el interruptor; la app sigue con captura manual y no se pierde nada porque las propuestas no aceptadas nunca entraron al expediente.
- Rollback de código: volver a la imagen anterior. Con datos reales no se hace `downgrade` de tablas clínicas ni se quitan los disparadores de inmutabilidad: solo migraciones hacia adelante. Los archivos no se borran en un rollback.
- Cambio de proveedor (IA, almacenamiento, escáner): por configuración, detrás de la interfaz (ADR 0004 y 0005).

## Cost
No estimado. No hay precios verificados de transcripción, LLM, visión, almacenamiento ni escaneo: los miden los spikes QRX-005 y QRX-006 («costo por consulta») y se anotan en los ADR al aceptarlos. Orden de magnitud del uso **[estimación sin verificar]**: un dictado de ~20 s por consulta y de dos a cinco documentos por paciente quirúrgico; el volumen de un consultorio es de decenas de consultas al día, no de miles.

## Dependencias nuevas
Cada una se registra con `uak decision` (licencia, mantenimiento, CVEs) y se pide al dueño de `pyproject.toml` (QRX-001): detección de tipo por contenido, recodificación de imágenes, conversión de PDF a imagen, cliente de almacenamiento, escáner antimalware, clientes de los proveedores de IA y lector de QR (QRX-006). Esta spec no elige librerías.

## Tasks
Ya existen en `.uak/TASKS.md`: QRX-007 (tablas y disparadores de arriba) → QRX-015 (nota) → QRX-016 (dictado, crea `proveedores_ia.py`) y QRX-017 (receta) → QRX-024 (historial); QRX-019 (liga, subida, almacenamiento) → QRX-020 (extracción); QRX-011 (bitácora) y QRX-013 (consentimiento en el formulario).

Huecos del backlog, para un PR `plan:` aparte (esta tarea no edita `.uak/TASKS.md`):
- QRX-007: faltan en `IDEA.md` §6 las tablas `adendas`, `archivos`, `audios_dictado`, `avisos_privacidad`, `consentimientos`, `recetas_frecuentes`, los disparadores de inmutabilidad y `consultorios.ia_habilitada`.
- QRX-011: `registrar_ia` necesita `estado_tecnico`, resultado nulo hasta resolverse y resultado por campo.
- QRX-019: no menciona escaneo antimalware, recodificación de imágenes, consentimiento en la liga (U1, U2) ni `GET /api/ligas/{token}`; `EscanerDeArchivos` no tiene archivo en sus Paths.
- QRX-016 y QRX-020: no mencionan la comprobación de consentimiento e `ia_habilitada` (P4) ni el límite de llamadas.
- QRX-013: debe guardar el consentimiento con versión del aviso y finalidades, con `ia_terceros` como casilla aparte (P1, P2); QRX-014 debe ligar ese consentimiento al paciente al convertir la solicitud solo si el paciente no tiene registros (P2c).
- QRX-009 / spec 001: implementar la matriz ya actualizada (668662c) cuando el PR #1 se integre.
- Nadie tiene la pantalla para registrar y revocar consentimientos ni para editar el aviso de privacidad del consultorio.
- Borrado de audios tras la retención (D11): hace falta un trabajo programado; no hay tarea que lo tenga.
