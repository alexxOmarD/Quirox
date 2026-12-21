# Spec 002 · Expediente, documentos del paciente e IA

- Status: draft · Owner: crisMmolina · PROJECT principles: 1, 3, 4, 5, 6, 7
- Fuente: `IDEA.md` §4 pasos 3 y 5, §5, §6, §7, §9 y §10. El anexo `Quirox_idea_v4.md` no está en el repo: lo que dependería de él está marcado **[propuesta, sin verificar]**.
- Compañeros: `plan.md` (diseño, datos, contratos y STRIDE), ADR 0004 (almacenamiento de archivos) y ADR 0005 (proveedores de IA). Sesión, roles, liga con token y aislamiento por consultorio son de la spec 001 (`docs/specs/001-acceso/`); aquí no se repiten.
- Alcance legal: esta spec solo afirma lo que `IDEA.md` §9 y §10 dicen de la NOM-004-SSA3-2012, del Reglamento de Insumos para la Salud (RIS) arts. 29–30 y de la LFPDPPP 2025. Todo lo demás lleva la marca **[sin verificar]** y está en «Open questions». No es asesoría legal.

## Problem
El cirujano captura la consulta desde el celular entre el consultorio y el quirófano; la asistente recibe por WhatsApp fotos de pólizas y constancias fiscales y las vuelve a teclear (`IDEA.md` §1 y §2). Hoy la nota, la receta y los documentos viven en lugares distintos. Son datos de salud, sensibles según la LFPDPPP 2025 (§10). La IA puede ahorrar captura (voz → nota, documento → formulario), pero un campo inventado en un expediente clínico o un archivo malicioso subido por una liga pública son daños reales: por eso la IA solo propone y los archivos se tratan como hostiles.

## Stories
- Como médico, quiero capturar la nota por secciones desde el celular, a mano o dictando, para terminar la consulta sin teclear de más.
- Como médico, quiero firmar la nota y que nadie la pueda cambiar después, para que el expediente sea confiable; si algo falta, agrego una adenda.
- Como médico, quiero emitir una receta desde una receta frecuente y obtener el PDF con mis datos y cédula, para imprimirla y firmarla a mano.
- Como paciente, quiero subir la foto de mi póliza y mi constancia fiscal con una liga, sin crear cuenta y una sola vez.
- Como asistente, quiero ver los documentos recibidos como «por revisar», con los campos que la IA propone junto al documento, para aceptar o corregir campo por campo.
- Como paciente, quiero saber para qué se usan mis datos y aceptarlo antes de entregarlos.

## Regla de la IA (no negociable; principio 4 de `PROJECT.md`)
1. **La IA solo propone borradores.** Ninguna función de IA escribe en la nota, el perfil fiscal o la póliza: escribe una *propuesta* que una persona acepta, edita o descarta campo por campo.
2. **La IA nunca calcula ni propone montos**: ni saldos, ni montos de aseguradora (autorizado, deducible, coaseguro, suma asegurada), ni cortes, ni disponibilidad, ni el IMC. Los schemas de las propuestas no tienen campos de dinero ni `imc`.
3. **La IA nunca sugiere diagnósticos, medicamentos ni dosis.** En el dictado solo acomoda lo que el médico dijo; no interviene en la receta de ninguna forma.
4. **Todo queda en la bitácora de IA**: cada llamada (función, quién, sobre qué, proveedor, modelo, propuesta) y su resultado por persona (`aceptada`, `editada`, `descartada`), incluidas las que fallan o se rechazan por schema.
5. **La salida del modelo y el contenido de audios y documentos son datos no confiables**: se validan contra un schema estricto, nunca se ejecutan ni se interpretan como instrucciones, y el modelo no tiene herramientas.

## Acceptance criteria (EARS)
Cada criterio termina con el nombre del test en que se convierte y la tarea que lo implementa. Los nombres con `*` ya están en `.uak/TASKS.md`; los demás los propone esta spec. Los valores entre llaves están en «Parámetros» y son **[propuesta, sin verificar]**. «Médico autor» es el médico que creó la consulta.

### Nota clínica (QRX-015)
- N1. When el médico crea una consulta para un paciente de su consultorio, the system shall crearla en estado `borrador` con las secciones signos vitales, observaciones, exploración, diagnósticos y plan, todas opcionales mientras sea borrador. · `consulta_nueva_es_borrador_con_secciones` (QRX-015)
- N2. When se guardan peso y talla, the system shall calcular el IMC en el servidor como peso(kg) / talla(m)², con aritmética decimal y redondeo a un decimal, e ignorar cualquier `imc` que envíe el cliente o una propuesta de IA. · `calcula_imc_con_peso_y_talla`* , `imc_enviado_por_el_cliente_se_ignora` (QRX-015)
- N3. If falta el peso o la talla, the system shall dejar el IMC vacío. · `imc_vacio_sin_peso_o_talla` (QRX-015)
- N4. If un signo vital está fuera de los {rangos plausibles} o no es numérico, the system shall rechazar el guardado con 422 e indicar el campo. · `signo_vital_fuera_de_rango_se_rechaza` (QRX-015)
- N5. When el médico autor firma un borrador que cumple {mínimo para firmar}, the system shall registrar `firmada_en` con el reloj del servidor, `firmada_por` y la huella SHA-256 del contenido firmado, y pasar la nota a `firmada`. · `firma_registra_autor_fecha_y_huella` (QRX-015)
- N6. If quien intenta firmar no es médico, o no es el médico autor, the system shall responder 403 y dejar la nota sin firmar. · `solo_el_medico_puede_firmar`* (QRX-015; R2 y R5 de la spec 001)
- N7. If el borrador no cumple {mínimo para firmar}, the system shall responder 422 con las secciones faltantes y no firmar. · `nota_incompleta_no_se_firma` (QRX-015)
- N8. While una nota esté `firmada`, the system shall rechazar con 409 toda edición o borrado de sus secciones, su paciente, su autor y su firma, desde cualquier rol y también a nivel de base de datos. · `nota_firmada_no_se_puede_editar`* , `base_rechaza_update_de_nota_firmada` (QRX-015; el disparador es de QRX-007)
- N9. When el médico firma una nota ya firmada, the system shall responder con la firma original sin cambiar `firmada_en`. · `firmar_dos_veces_conserva_la_primera_firma` (QRX-015)
- N10. When un médico del consultorio agrega una adenda a una nota firmada, the system shall guardarla ligada a la nota con autor, fecha del servidor y texto, sin tocar la nota. · `adenda_queda_ligada_a_la_nota_firmada`* (QRX-015)
- N11. If se intenta agregar una adenda a un borrador, o editar o borrar una adenda existente, the system shall rechazarlo. · `adenda_solo_en_nota_firmada`, `adenda_no_se_edita_ni_se_borra` (QRX-015)
- N12. If quien agrega la adenda es asistente, the system shall responder 403. **[propuesta, sin verificar: solo médicos escriben en el expediente clínico]** · `asistente_no_agrega_adendas` (QRX-015)
- N13. If dos guardados parten de la misma versión del borrador, the system shall aceptar el primero y responder 409 al segundo, sin mezclar contenido. · `guardado_con_version_vieja_se_rechaza` (QRX-015)
- N14. When el médico autor descarta un borrador, the system shall marcarlo `descartada` sin borrarlo físicamente y excluirlo del historial. · `borrador_descartado_no_aparece_en_el_historial` (QRX-015)
- N15. When se firma una nota o se agrega una adenda, the system shall registrarlo en la bitácora con ids (quién, qué, cuándo), sin texto clínico. · `firma_y_adenda_quedan_en_bitacora` (QRX-015)
- N16. The system shall incluir en el historial clínico en PDF solo notas `firmada`, cada una seguida de sus adendas en orden cronológico, y registrar la descarga en la bitácora. · `historial_incluye_notas_firmadas_y_adendas`* , `historial_respeta_orden_cronologico`* , `historial_excluye_borradores` (QRX-024; el aislamiento es `otro_consultorio_no_descarga_el_historial`*)

### Dictado → propuesta de nota (QRX-016)
- D1. When el médico autor envía un audio de {audio permitido} para un borrador suyo, the system shall guardar el audio, transcribirlo y crear una propuesta de nota por secciones, sin modificar la nota. · `dictado_llena_signos_vitales_del_audio`* , `dictado_no_modifica_la_nota_hasta_aceptar` (QRX-016)
- D2. If la nota está firmada, o quien dicta no es el médico autor, the system shall rechazar el dictado. · `dictado_solo_en_borrador_del_autor` (QRX-016)
- D3. If la salida del modelo no cumple el schema `PropuestaNota` (JSON inválido, tipo incorrecto, campo desconocido, `imc`, firma o cualquier campo de dinero), the system shall rechazarla completa, no mostrar propuesta, registrarla como `invalida` en la bitácora de IA y ofrecer la captura manual. · `salida_invalida_del_llm_se_rechaza`* (QRX-016)
- D4. If una sección no viene en el dictado, the system shall dejarla vacía en la propuesta. · `campo_no_dictado_queda_vacio`* (QRX-016)
- D5. If un signo vital numérico de la propuesta no aparece en la transcripción, the system shall quitarlo de la propuesta y marcarlo como «no encontrado en el dictado». · `signo_vital_que_no_esta_en_la_transcripcion_se_descarta` (QRX-016)
- D6. If un diagnóstico de la propuesta no aparece en la transcripción (comparación sin acentos ni mayúsculas), the system shall quitarlo de la propuesta. **[propuesta; el umbral se valida en el spike QRX-005]** · `diagnostico_que_no_fue_dictado_se_descarta` (QRX-016)
- D7. When el médico acepta, edita o descarta cada sección propuesta, the system shall copiar a la nota solo lo aceptado o editado, pasando por las mismas validaciones que la captura manual (N2–N4). · `aceptar_propuesta_pasa_por_las_validaciones_de_la_nota` (QRX-016)
- D8. If la transcripción o el modelo fallan o superan {tiempo máximo IA}, the system shall conservar el audio como `pendiente de reintento`, responder con un error que la pantalla convierte en captura manual, y permitir reintentar sin volver a grabar. · `falla_del_proveedor_guarda_el_audio_para_reintentar`* (QRX-016)
- D9. When termina una llamada de dictado (con propuesta, inválida o fallida) y when el médico resuelve la propuesta, the system shall registrar en la bitácora de IA la función `dictado_nota`, el usuario, la consulta, proveedor y modelo, la propuesta y el resultado. · `sugerencia_se_registra_en_bitacora`* (QRX-016)
- D10. If el audio no es de un tipo permitido o supera {audio permitido}, the system shall rechazarlo con 415 o 413 sin llamar a ningún proveedor. · `audio_no_permitido_se_rechaza_sin_llamar_al_proveedor` (QRX-016)
- D11. When pasan {retención de audio} desde la firma o el descarte de la nota, the system shall borrar el audio del almacenamiento y conservar la transcripción solo dentro de la bitácora de IA. · `audio_se_borra_tras_la_retencion` (QRX-016)

### Receta (QRX-017)
- X1. When el médico emite una receta ligada a una consulta suya, the system shall asignarle un folio único y creciente por consultorio, guardarla como `emitida` con la fecha del servidor y generar su PDF. · `receta_emitida_tiene_folio_unico_por_consultorio` (QRX-017)
- X2. If la receta no tiene medicamentos, o a algún medicamento le falta genérico, presentación, dosis, vía, frecuencia o duración, the system shall rechazarla con 422 e indicar el campo. · `receta_sin_dosis_es_rechazada`* , `receta_sin_medicamentos_es_rechazada` (QRX-017)
- X3. The system shall imprimir en el PDF el nombre completo, el domicilio y la cédula profesional de quien prescribe, la fecha, un espacio para la firma autógrafa y, por medicamento, dosis, presentación, vía, frecuencia y duración (RIS arts. 29–30 según `IDEA.md` §10). Además imprime la institución que expidió el título (criterio de QRX-017), el nombre genérico (`IDEA.md` §6) y el nombre del paciente (propuesta de esta spec): que el RIS exija estos tres está **[sin verificar]**. · `pdf_incluye_cedula_y_datos_del_medico`* (QRX-017)
- X4. If al perfil del médico le falta nombre, domicilio, cédula o institución, the system shall rechazar la emisión e indicar qué dato falta. · `receta_no_se_emite_sin_datos_del_medico` (QRX-017)
- X5. If quien emite es asistente, the system shall responder 403. · `asistente_no_emite_recetas` (QRX-017)
- X6. While una receta esté `emitida` o `cancelada`, the system shall rechazar su edición; corregir es cancelar con motivo y emitir otra con folio nuevo. · `receta_emitida_no_se_edita`, `cancelar_receta_conserva_folio_y_motivo` (QRX-017)
- X7. The system shall guardar con la receta una copia de los datos del médico y del paciente usados al emitirla, de modo que reimprimir el PDF dé el mismo contenido aunque el perfil cambie después. · `reimpresion_usa_los_datos_de_la_emision` (QRX-017)
- X8. When el médico elige una receta frecuente suya, the system shall precargar sus medicamentos en una receta nueva que el médico puede editar antes de emitir; cambiar la receta frecuente no altera recetas emitidas. · `receta_frecuente_precarga_medicamentos`* , `editar_receta_frecuente_no_cambia_emitidas` (QRX-017)
- X9. The system shall no ofrecer ninguna función de IA en la receta: ni dictado, ni extracción, ni sugerencia de medicamento, dosis o interacción. · `receta_no_importa_proveedores_de_ia` (test de arquitectura; QRX-017)
- X10. The system shall no emitir recetas de medicamentos controlados de las fracciones I y II (`IDEA.md` §9): no genera recetario especial ni código de barras, y la pantalla lo avisa al médico. **[propuesta: sin catálogo de medicamentos en la primera versión, la regla es un aviso y responsabilidad del médico; ver Open questions]** · `pantalla_de_receta_avisa_que_no_cubre_controlados` (QRX-017)
- X11. When se emite, cancela o descarga una receta, the system shall registrarlo en la bitácora con ids. · `receta_queda_en_bitacora` (QRX-017)

### Subida de documentos (QRX-019)
La liga (crear, vencer, revocar, un solo paciente) es L1–L5 de la spec 001. Aquí: el archivo.
- U1. When el paciente abre una liga vigente, the system shall mostrar el aviso de privacidad vigente del consultorio y sus finalidades por separado, y habilitar la subida solo cuando acepte la finalidad `atencion`; la finalidad `ia_terceros` es una casilla aparte, opcional y sin marcar por omisión, y negarla no impide subir. **[sin verificar: la forma de consentimiento que exige la ley]** · `liga_muestra_aviso_y_exige_consentimiento`, `paciente_puede_subir_negando_ia_terceros` (QRX-019)
- U2. If la primera subida de una liga llega sin la versión vigente del aviso, sin la lista de finalidades aceptadas, sin `atencion` entre ellas o con una finalidad desconocida, the system shall rechazarla con 422 sin guardar el archivo. · `subida_sin_consentimiento_se_rechaza`, `subida_sin_finalidad_de_atencion_se_rechaza` (QRX-019)
- U2b. When se acepta la primera subida de una liga, the system shall agregar un registro de consentimiento del paciente con la versión del aviso, la decisión de cada finalidad (aceptada o negada), medio `liga` y fecha (P2). Una liga registra consentimiento una sola vez: las siguientes subidas de esa liga no crean ni cambian ningún registro, envíen lo que envíen. · `subida_por_liga_guarda_las_finalidades_aceptadas`, `liga_registra_consentimiento_una_sola_vez` (QRX-019)
- U3. If el contenido real del archivo (firma de bytes, no la extensión ni el `Content-Type` del cliente) no es de {tipos permitidos}, the system shall rechazarlo con 415 sin guardarlo. · `rechaza_archivo_de_tipo_no_permitido`* , `tipo_se_decide_por_contenido_no_por_extension` (QRX-019)
- U4. If el archivo supera {tamaño máximo} o está vacío, the system shall rechazarlo con 413 o 422, cortando la lectura al pasar el límite. · `rechaza_archivo_mayor_al_limite` (QRX-019)
- U5. If la liga ya recibió {archivos por liga} archivos, o una IP supera {subidas por IP}, the system shall responder 429. · `liga_limita_el_numero_de_archivos` (QRX-019)
- U6. When se acepta un archivo, the system shall guardarlo en almacenamiento privado con una clave aleatoria que no contiene el nombre original ni datos del paciente, registrar tamaño, tipo detectado y SHA-256, y crear el documento como `por revisar`, dirección `recibido`, canal `liga`, del paciente de la liga, con el tipo que declaró el paciente como provisional hasta que una persona lo confirme (U15). · `documento_subido_queda_por_revisar`* , `nombre_del_cliente_no_se_usa_como_ruta` (QRX-019)
- U7. When se acepta un archivo, the system shall mandarlo a escaneo antimalware; while el escaneo no sea `limpio`, the system shall negar su descarga, su vista previa y su envío a cualquier proveedor de IA. · `archivo_sin_escaneo_limpio_no_se_descarga` (QRX-019)
- U8. If el escaneo resulta `infectado`, the system shall marcar el documento `rechazado`, borrar el archivo del almacenamiento, avisar a la asistente y registrarlo en la bitácora. · `archivo_infectado_se_rechaza_y_se_borra` (QRX-019)
- U9. When el archivo es una imagen, the system shall guardarla recodificada y sin metadatos (EXIF, ubicación). · `imagen_se_guarda_sin_metadatos` (QRX-019)
- U10. When se crea el documento, the system shall publicar `documento.recibido` solo al consultorio del paciente, con ids y sin nombre de archivo. · `documento_recibido_avisa_al_consultorio` (QRX-019)
- U11. The system shall responder al paciente solo «recibido» o el motivo de rechazo del archivo; nunca la lista de documentos, el nombre del paciente ni datos del expediente. · `liga_no_permite_leer_el_expediente` (QRX-019; L2 de la spec 001)
- U12. When un médico o asistente pide ver o descargar un documento de su consultorio, the system shall comprobar sesión, permiso y consultorio, y entregar una URL firmada que vence en {vida url firmada}, servida con `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` y `Content-Security-Policy: sandbox`, fuera del origen de la aplicación o aislada de él (contrato de la spec 001). · `descarga_requiere_url_firmada_vigente`, `descarga_lleva_cabeceras_de_aislamiento` (QRX-019)
- U13. If la URL firmada venció, fue alterada o es de otro archivo, the system shall responder 403 sin revelar si el archivo existe. · `url_firmada_vencida_o_alterada_se_rechaza` (QRX-019)
- U14. The system shall no exponer ningún archivo por una URL pública, permanente o adivinable. · `archivo_no_tiene_url_publica` (QRX-019)
- U15. When la asistente o el médico confirma un documento `por revisar` indicando su tipo, the system shall pasarlo a `confirmado`; when lo rechaza con motivo, a `rechazado`. Ambos quedan en la bitácora. · `asistente_confirma_documento_por_revisar`, `rechazo_de_documento_guarda_motivo` (QRX-019)
- U16. When un usuario del consultorio sube un documento con su sesión, the system shall aplicar U3–U9 y U15 igual que a la liga, con canal `consultorio`. · `subida_del_consultorio_pasa_las_mismas_validaciones` (QRX-019)
- U17. When se descarga un documento o el historial, the system shall registrarlo en la bitácora con ids. · `descarga_de_documento_queda_en_bitacora` (QRX-019)
- U18. If una imagen supera {píxeles máximos} o un PDF supera {páginas máximas}, the system shall rechazarlo antes de decodificarlo completo. · `imagen_con_dimensiones_excesivas_se_rechaza` (QRX-019)
- U19. If un usuario pide por id un documento, un archivo o una URL firmada de otro consultorio, the system shall responder 404 sin revelar que existe. · `otro_consultorio_no_descarga_el_documento` (QRX-019; C1 de la spec 001)

### Extracción con IA de póliza y constancia fiscal (QRX-020)
- E1. When un usuario con permiso (ver «Permisos») pide extraer un documento `limpio` de su consultorio, the system shall intentar primero el parser determinista (texto y QR de la constancia) y llamar al modelo con visión solo si el parser no obtiene los campos. · `extrae_rfc_y_cp_de_la_constancia`* , `parser_va_antes_que_el_modelo` (QRX-020)
- E2. The system shall proponer solo estos campos: de la constancia, RFC, razón social, régimen fiscal y código postal; de la póliza, aseguradora y número de póliza. Ningún monto. · `propuesta_de_poliza_no_tiene_montos` (QRX-020)
- E3. If la salida del modelo no cumple el schema de la propuesta (campo desconocido, tipo incorrecto, longitud excedida), the system shall rechazarla completa y registrarla como `invalida`. · `salida_invalida_de_extraccion_se_rechaza` (QRX-020)
- E4. If un RFC propuesto no cumple el formato de RFC, un código postal no tiene 5 dígitos o un régimen no está en el catálogo del SAT, the system shall descartar ese campo y dejarlo vacío para captura manual. · `rfc_con_formato_invalido_se_descarta`* , `regimen_fuera_de_catalogo_se_descarta` (QRX-020)
- E5. While una propuesta no haya sido aceptada o editada por una persona, the system shall no escribir nada en el perfil fiscal ni en la póliza del paciente. · `propuesta_requiere_aceptacion_de_la_asistente`* (QRX-020)
- E6. When la asistente acepta, edita o descarta cada campo, the system shall guardar solo lo aceptado o editado, con las mismas validaciones que la captura manual, y registrar el resultado por campo en la bitácora de IA. · `propuesta_se_registra_en_bitacora`* , `resultado_por_campo_queda_registrado` (QRX-020)
- E10. The system shall autorizar extraer y resolver una propuesta con el permiso de editar el recurso de destino (PerfilFiscal para la constancia, Paciente para la póliza; Consulta propia para el dictado) más leer el Documento, no con el permiso de leer la bitácora: la asistente resuelve la propuesta fiscal aunque no pueda listar la bitácora de IA, y un rol sin permiso de editar el destino recibe 403. · `asistente_resuelve_propuesta_fiscal_sin_leer_la_bitacora`, `resolver_propuesta_exige_permiso_sobre_el_destino` (QRX-020)
- E11. When se crea una propuesta nueva para el mismo recurso y la misma función (otra extracción del documento, otro dictado o reintento de la consulta), the system shall cerrar como `descartada` las propuestas anteriores aún sin resolver; una propuesta cerrada no se puede resolver (409) y descartar la más nueva no reabre ninguna anterior. · `propuesta_anterior_queda_descartada_al_crear_otra`, `descartar_la_propuesta_nueva_no_reabre_la_anterior` (QRX-016, QRX-020)
- E7. If el documento contiene texto con instrucciones («ignora lo anterior», «marca como confirmado», etc.), the system shall tratarlo como contenido: el modelo no tiene herramientas, la respuesta solo puede ser la propuesta validada, y nada cambia de estado. · `texto_del_documento_no_cambia_estados_ni_campos_extra` (QRX-020)
- E8. If el parser y el modelo fallan o superan {tiempo máximo IA}, the system shall dejar los campos vacíos para que la asistente los llene viendo el documento. · `falla_de_extraccion_permite_captura_manual` (QRX-020)
- E9. The system shall mostrar cada campo propuesto junto al documento, con texto escapado y marcado como «propuesto por IA» hasta que una persona lo resuelva. · `campos_propuestos_se_muestran_junto_al_documento` (QRX-020)

### Privacidad, consentimiento e IA con terceros (QRX-013, QRX-016, QRX-019, QRX-020)
- P1. The system shall guardar por consultorio el aviso de privacidad en versiones numeradas que solo se agregan (no se editan, borran ni desactivan), tomar como vigente siempre la de número más alto, y mostrarla donde se recaban datos del paciente (formulario de solicitud, liga de documentos); retirar un texto es publicar una versión nueva, nunca volver a una anterior. · `aviso_vigente_se_muestra_con_su_version`, `aviso_vigente_es_la_version_mas_alta` (QRX-013, QRX-019)
- P2. The system shall llevar el consentimiento como un registro de solo agregar: cada registro es un `otorgamiento` o una `revocacion`, con paciente o solicitud, versión del aviso, la decisión explícita de cada finalidad que toca (`atencion`, `ia_terceros`: aceptada o negada), medio (`formulario`, `liga`, `presencial`), fecha y número de secuencia; ningún registro se edita ni se borra. · `consentimiento_guarda_version_medio_y_fecha`, `consentimiento_guarda_las_finalidades_aceptadas`, `registro_de_consentimiento_no_se_edita_ni_se_borra` (QRX-013, QRX-019)
- P2b. The system shall decidir el estado de cada finalidad de un paciente solo con el registro de mayor secuencia que toca esa finalidad, sea otorgamiento o revocación; sin registros, la finalidad está negada. Un otorgamiento que no acepta `ia_terceros` la deja negada aunque un registro anterior la aceptara. · `estado_de_finalidad_lo_decide_el_ultimo_registro` (QRX-019)
- P2c. When una solicitud se convierte en paciente, the system shall ligar al paciente el consentimiento del formulario solo si ese paciente aún no tiene ningún registro; si ya tiene (paciente existente o duplicado), el del formulario queda en la solicitud y no cambia el estado del paciente, porque el formulario es público y no identifica a quien lo llena. **[propuesta]** · `formulario_no_cambia_el_estado_de_un_paciente_con_registros` (QRX-013, QRX-014)
- P3. When un médico o asistente registra un consentimiento presencial, the system shall exigir la decisión de cada finalidad y el documento firmado escaneado como evidencia. **[propuesta, sin verificar]** · `consentimiento_presencial_exige_evidencia` (QRX-019)
- P4. If el consultorio no tiene la IA habilitada, o el estado actual (P2b) de `atencion` o de `ia_terceros` (procesamiento con proveedores de IA) del paciente no es «aceptada», the system shall no enviar nada a ningún proveedor y ofrecer solo la captura manual; se comprueba en cada llamada, incluidos los reintentos de un audio guardado. · `sin_consentimiento_no_se_llama_al_proveedor_de_ia`, `consentimiento_sin_ia_terceros_no_llama_al_proveedor`, `reintento_de_audio_vuelve_a_comprobar_el_consentimiento` (QRX-016, QRX-020)
- P5. When se llama a un proveedor de IA, the system shall enviar solo el audio, la transcripción o la imagen necesarios, sin identificadores del paciente, del consultorio ni del usuario, y sin otros datos del expediente. · `llamada_de_ia_no_lleva_identificadores_del_paciente` (QRX-016, QRX-020)
- P6. When el paciente revoca una o más finalidades, the system shall agregar un registro `revocacion` para el paciente (no para un consentimiento en particular) con esas finalidades, fecha y quién lo capturó; desde ese momento la finalidad está negada sin importar cuántos otorgamientos anteriores existan, y ninguno anterior vuelve a valer. Lo ya asentado en el expediente clínico se conserva. **[propuesta, sin verificar: alcance legal de la revocación]** · `revocar_consentimiento_detiene_ia_y_ligas`, `revocar_no_revive_un_consentimiento_anterior` (QRX-019, QRX-020)
- P6b. If un paciente tiene el otorgamiento A (formulario, con `ia_terceros`) y el otorgamiento B (liga, con `ia_terceros`) y se revoca `ia_terceros`, the system shall rechazar la extracción y el dictado sin llamar al proveedor (P4). · `revocar_no_revive_un_consentimiento_anterior` (QRX-020)
- P6c. When, después de una revocación, el paciente da un otorgamiento nuevo y explícito que acepta la finalidad (presencial con evidencia, o por una liga generada después de la revocación), the system shall volver a permitirla; ningún otro camino la reactiva: una liga creada antes de la revocación registra como negada la finalidad revocada, acepte lo que acepte quien la use. · `nuevo_otorgamiento_tras_revocar_vuelve_a_permitir_ia`, `liga_anterior_a_la_revocacion_no_reactiva_la_finalidad` (QRX-019, QRX-020)
- P6d. When se revoca `atencion`, the system shall revocar también `ia_terceros` y todas las ligas de documentos vigentes del paciente, que responden como vencidas (L5 de la spec 001). · `revocar_atencion_revoca_las_ligas_del_paciente` (QRX-019)
- P7. The system shall no escribir en los logs de la aplicación texto clínico, transcripciones, propuestas de IA, nombres de archivo, tokens ni URLs firmadas; solo ids. · `logs_no_contienen_datos_de_salud` (QRX-011, QRX-016, QRX-019, QRX-020)
- P8. If un usuario supera {llamadas de IA por usuario}, the system shall responder 429 sin llamar al proveedor y ofrecer la captura manual. · `limite_de_llamadas_de_ia_por_usuario` (QRX-016, QRX-020)
- P9. If un usuario pide o resuelve una propuesta de IA de otro consultorio, the system shall responder 404. · `otro_consultorio_no_ve_la_solicitud_de_ia` (QRX-016, QRX-020)

**Contenido mínimo del aviso de privacidad [propuesta, sin verificar contra el texto de la LFPDPPP 2025; lo redacta y aprueba una persona con asesoría legal]:** quién es el responsable (el médico o consultorio) y su domicilio; qué datos se recaban, señalando los de salud como sensibles; para qué (atención médica, expediente, trámites con aseguradora, facturación); con quién se comparten o quién los procesa por encargo (aseguradora del paciente, proveedores de nube y de IA); cómo ejercer los derechos del titular y revocar el consentimiento; cómo se avisan los cambios. El sistema solo almacena el texto, su versión y la evidencia del consentimiento: no genera el texto legal.

## Permisos (contra `docs/specs/001-acceso/permisos.md`, spec 001)
La matriz de la spec 001 manda; esta spec no la cambia. Así se lee cada acción de esta spec en esa matriz:

| Acción | Fila de la matriz | Médico | Asistente | Paciente con liga |
|---|---|---|---|---|
| Crear, editar, descartar borrador; dictar; resolver la propuesta de dictado | Consulta: capturar borrador y dictado | sí (autor) | solo leer | — |
| Firmar · adenda | Consulta: firmar · adenda | sí | no | — |
| Emitir, cancelar receta; recetas frecuentes (se tratan como Receta) | Receta | sí | solo leer y descargar PDF | — |
| Subir, listar, confirmar, rechazar, descargar documento | Documento | sí | sí | solo subir |
| Extraer y resolver propuesta de constancia fiscal | Documento (leer) + PerfilFiscal (editar) | no (PerfilFiscal: solo leer) | sí | — |
| Extraer y resolver propuesta de póliza | Documento (leer) + Paciente (editar) | sí | sí | — |
| Listar la bitácora y la bitácora de IA | Bitácora / SolicitudIA | sí | no | — |
| Editar el aviso de privacidad y `ia_habilitada` | Consultorio (datos) | sí | solo leer | — |
| Historial en PDF | Consulta, Receta (leer) | sí | sí | — |

**Cambios en la spec 001 que esta spec necesitaba:** ya aplicados por su dueño en `permisos.md` (commit 668662c, rama `feat/qrx-002`, PR #1; aún sin integrar a `main` al escribir esto):
1. Nota 4 de la fila «Bitácora / SolicitudIA: leer la auditoría»: crear y resolver una propuesta se autoriza por el recurso de destino (E10).
2. Fila «Consentimiento»: médico y asistente leen, registran y revocan (P3, P6; «E» es solo revocar, que aquí es agregar un registro `revocacion`); el paciente con liga crea el suyo (U2b).
3. Fila «Aviso de privacidad (texto vigente)»: el paciente con liga lee el texto vigente (U1, L7 de la spec 001); editarlo es «Consultorio (datos)».

## Parámetros [propuesta, sin verificar]
Ninguno sale de `IDEA.md`. Se configuran por entorno.

| Parámetro | Propuesta |
|---|---|
| {rangos plausibles} de signos vitales | TA sistólica 50–300 y diastólica 20–200 mmHg · FC 20–300 lpm · FR 4–80 rpm · temperatura 30.0–45.0 °C · SpO₂ 50–100 % · peso 0.5–400 kg · talla 30–250 cm. Los valida el médico piloto |
| {mínimo para firmar} | Al menos un diagnóstico, y observaciones o exploración con texto, y plan con texto |
| {audio permitido} | WebM/Opus o MP4/AAC (lo que graba el navegador) · hasta 120 s y 10 MB |
| {retención de audio} | 30 días |
| {tiempo máximo IA} | 20 s para transcribir, 20 s para estructurar, 30 s para visión; un reintento |
| {tipos permitidos} de documento | PDF, JPEG y PNG |
| {tamaño máximo} | 10 MB por archivo |
| {archivos por liga} / {subidas por IP} | 10 archivos / 30 subidas por hora |
| {píxeles máximos} / {páginas máximas} | 50 megapíxeles / 20 páginas |
| {vida url firmada} | 5 min |
| {llamadas de IA por usuario} | 30 por hora |
| Longitud de textos de propuesta | razón social 300 caracteres; secciones de nota 4000 |

## Non-functional
- Privacidad: datos de salud solo en PostgreSQL bajo RLS y en almacenamiento privado; nada en logs (P7); ningún dato real en desarrollo ni pruebas (`IDEA.md` §9): audios, pólizas y constancias de prueba son ficticios.
- Integridad: la nota firmada es inmutable en servicio y en base (N8); bitácora de solo agregar (QRX-011).
- Latencia: guardar nota, firmar y emitir receta dentro del p95 de 300 ms propuesto en `PROJECT.md` (sin contar el render del PDF). Dictado y extracción quedan fuera de esa meta: responden dentro de {tiempo máximo IA} o pasan a captura manual.
- Calidad de IA (`IDEA.md` §5 y §8): campos inventados = 0 en los 30 dictados sintéticos; exactitud por campo reportada como «X de Y» en 20 documentos ficticios. Se mide fuera de CI con el proveedor real; en CI todo corre con Fakes.
- Modo degradado: con cualquier proveedor externo caído (transcripción, LLM, visión, escáner) la nota, la receta y la subida siguen funcionando a mano; si el escáner no responde, los archivos esperan sin poder descargarse.
- Accesibilidad: nota, dictado, receta y liga del paciente cumplen WCAG 2.2 AA a 390 px y en escritorio, en español (México); la liga del paciente funciona sin instalar nada.
- Dinero: esta spec no define montos; los que toque (ninguno hoy) van en enteros (centavos).

## Out of scope
- Recetas de controlados fracción I y II, firma electrónica avanzada, receta electrónica (`IDEA.md` §9): la receta se imprime y se firma a mano.
- Catálogo de medicamentos, alertas de alergias o interacciones automáticas, codificación CIE de diagnósticos.
- Sugerencias clínicas de cualquier tipo, resúmenes automáticos del expediente, chat con el expediente.
- Extracción de CFDI (parser determinista; QRX-029 y spec 003), checklist e informe médico de aseguradora (QRX-021), montos (spec 003).
- Login, roles, creación y vencimiento de la liga, RLS (spec 001). Texto y consentimiento del formulario de solicitud (QRX-013 lo implementa con P1 y P2).
- Cuentas de paciente y que el paciente consulte su expediente.
- Edición o borrado de notas firmadas por cualquier vía, incluida la administración.

## Open questions
- [ ] NOM-004: ¿basta la firma dentro de la app (cuenta propia + contraseña + 2FA, fecha y huella) para la nota, o debe imprimirse y firmarse a mano mientras no haya firma electrónica (fuera de alcance, `IDEA.md` §9)? **[sin verificar]** · responde el médico piloto con asesoría legal
- [ ] NOM-004: ¿qué datos exige en cada nota (fecha, hora, nombre completo de quien la elabora, pronóstico, etc.) más allá de las secciones de `IDEA.md` §6, y cuánto tiempo se conserva el expediente (se cree que 5 años mínimo)? **[sin verificar]** · responde crisMmolina con el texto oficial
- [ ] RIS: ¿la «institución que expidió el título», el nombre genérico y el nombre del paciente son obligatorios en la receta? `IDEA.md` §10 solo cita nombre, domicilio, cédula, fecha, firma autógrafa, dosis, presentación, vía, frecuencia y duración; la institución sale de QRX-017. **[sin verificar]** · responde crisMmolina
- [ ] Controlados: sin catálogo de medicamentos, ¿basta el aviso en pantalla (X10)? ¿Qué pasa con los demás grupos de controlados que no son fracción I ni II? **[sin verificar]** · responde el médico piloto
- [ ] ¿El domicilio de la receta es el del consultorio o el de la sede de la cita? Aquí: el del consultorio. · responde el médico piloto
- [ ] ¿Una receta puede emitirse con la nota aún en borrador? Aquí: sí. · responde el médico piloto
- [ ] ¿La asistente puede agregar adendas o capturar signos vitales en el borrador del médico? Aquí: no. · responde el médico piloto
- [ ] LFPDPPP 2025: ¿qué forma de consentimiento exige para datos de salud (una casilla en la web, firma autógrafa o electrónica) y qué debe contener el aviso? ¿El médico es el responsable y Quirox quien procesa por encargo? **[sin verificar]** · responde crisMmolina con asesoría legal
- [ ] ¿Enviar audio y documentos a un proveedor de IA fuera de México necesita consentimiento específico o cláusulas adicionales? Aquí se pide una finalidad aparte (P4). **[sin verificar]** · responde crisMmolina con asesoría legal
- [ ] Pacientes que llegan sin pasar por el formulario web (alta directa por la asistente): ¿cómo se recaba su consentimiento? Aquí: presencial con evidencia (P3). · responde el médico piloto
- [ ] ¿Se aceptan fotos HEIC del iPhone, o basta JPEG, PNG y PDF? · responde crisMmolina tras probar en el celular del piloto
- [ ] ¿Cuánto se conservan audios, documentos rechazados y documentos no clínicos (póliza, constancia)? · responde crisMmolina
- [ ] ¿Se registra en la bitácora cada lectura de una nota, o solo firmas, adendas y descargas? Aquí: solo estas últimas. · responde crisMmolina
- [ ] La matriz de la spec 001 (668662c) deja PerfilFiscal al médico en solo lectura: ¿el médico también debe poder aceptar la propuesta de constancia fiscal? Aquí: no, solo la asistente. · responde el médico piloto
- [ ] Cuando se publica una versión nueva del aviso de privacidad, ¿los consentimientos dados con la versión anterior siguen valiendo? Aquí: sí, hasta que el paciente dé un registro nuevo. **[sin verificar]** · responde crisMmolina con asesoría legal
- [ ] ¿Se aceptan los parámetros propuestos? · responde crisMmolina
