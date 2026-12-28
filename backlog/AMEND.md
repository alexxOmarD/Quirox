# Amended tasks (uak plan --amend)

Append-only; the last section of an ID replaces its section in the backlog. Why: Paths can grow before review.


## QRX-019 · Liga de documentos y expediente del paciente (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · `docs/specs/002-expediente-ia/`
- **Depends on:** QRX-001, QRX-003, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012
- **Paths:** app/routers/documentos.py, app/services/documentos.py, app/services/almacenamiento.py, app/tests/test_documentos.py, web/src/features/documentos/, web/src/features/liga-paciente/, app/main.py
- **Freeze-Allowed:** no
- **Acceptance:** La asistente genera una liga con token de un solo paciente y vencimiento; el paciente sube fotos o PDFs sin cuenta, Solo tipos y tamaños permitidos; el archivo nunca se sirve desde una URL pública sin firma, Los archivos caen en el expediente como "por revisar"; la asistente los confirma, Interfaz de almacenamiento con Fake (disco local en desarrollo), Es una sola tarea porque la liga, la subida y el almacenamiento comparten el mismo control de acceso, Revisión de `security-reviewer` sin hallazgos HIGH, Recipe: detail · Hero: expediente de documentos
- **Tests:** liga_vencida_rechaza_la_subida, liga_de_un_paciente_no_sube_a_otro, rechaza_archivo_de_tipo_no_permitido, documento_subido_queda_por_revisar
- **Verify:** `uv run pytest -q app/tests/test_documentos.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la generación y validación del token de la liga


## QRX-016 · Dictado por voz que llena la nota (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 3 · §5 · `docs/spikes/dictado.md`
- **Depends on:** QRX-001, QRX-005, QRX-011, QRX-015
- **Paths:** app/routers/dictado.py, app/services/dictado.py, app/services/proveedores_ia.py, app/tests/test_dictado.py, web/src/features/dictado/, app/services/almacenamiento.py
- **Freeze-Allowed:** no
- **Acceptance:** Grabar en el celular, transcribir y proponer la nota por secciones como borrador; el médico acepta, edita o descarta, La salida del LLM se valida contra el schema de Consulta; un campo que no viene en el dictado queda vacío, nunca se inventa, Interfaces de transcripción y LLM con Fakes; si el proveedor falla, el audio se guarda y se puede capturar a mano, Cada sugerencia queda en la bitácora de IA con su resultado, Recipe: flow · Hero: botón de dictado
- **Tests:** dictado_llena_signos_vitales_del_audio, campo_no_dictado_queda_vacio, salida_invalida_del_llm_se_rechaza, falla_del_proveedor_guarda_el_audio_para_reintentar, sugerencia_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_dictado.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** definir las interfaces `Transcriptor` y `Estructurador` en `app/services/proveedores_ia.py` con sus Fakes


## QRX-016 · Dictado por voz que llena la nota (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 3 · §5 · `docs/spikes/dictado.md`
- **Depends on:** QRX-001, QRX-005, QRX-011, QRX-015
- **Paths:** app/routers/dictado.py, app/services/dictado.py, app/services/proveedores_ia.py, app/tests/test_dictado.py, web/src/features/dictado/, app/services/almacenamiento.py, web/src/features/consulta/Editor.tsx
- **Freeze-Allowed:** no
- **Acceptance:** Grabar en el celular, transcribir y proponer la nota por secciones como borrador; el médico acepta, edita o descarta, La salida del LLM se valida contra el schema de Consulta; un campo que no viene en el dictado queda vacío, nunca se inventa, Interfaces de transcripción y LLM con Fakes; si el proveedor falla, el audio se guarda y se puede capturar a mano, Cada sugerencia queda en la bitácora de IA con su resultado, Recipe: flow · Hero: botón de dictado
- **Tests:** dictado_llena_signos_vitales_del_audio, campo_no_dictado_queda_vacio, salida_invalida_del_llm_se_rechaza, falla_del_proveedor_guarda_el_audio_para_reintentar, sugerencia_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_dictado.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** definir las interfaces `Transcriptor` y `Estructurador` en `app/services/proveedores_ia.py` con sus Fakes


## QRX-016 · Dictado por voz que llena la nota (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 3 · §5 · `docs/spikes/dictado.md`
- **Depends on:** QRX-001, QRX-005, QRX-011, QRX-015
- **Paths:** app/routers/dictado.py, app/services/dictado.py, app/services/proveedores_ia.py, app/tests/test_dictado.py, web/src/features/dictado/, app/services/almacenamiento.py, web/src/features/consulta/Editor.tsx, web/src/features/consulta/index.tsx
- **Freeze-Allowed:** no
- **Acceptance:** Grabar en el celular, transcribir y proponer la nota por secciones como borrador; el médico acepta, edita o descarta, La salida del LLM se valida contra el schema de Consulta; un campo que no viene en el dictado queda vacío, nunca se inventa, Interfaces de transcripción y LLM con Fakes; si el proveedor falla, el audio se guarda y se puede capturar a mano, Cada sugerencia queda en la bitácora de IA con su resultado, Recipe: flow · Hero: botón de dictado
- **Tests:** dictado_llena_signos_vitales_del_audio, campo_no_dictado_queda_vacio, salida_invalida_del_llm_se_rechaza, falla_del_proveedor_guarda_el_audio_para_reintentar, sugerencia_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_dictado.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** definir las interfaces `Transcriptor` y `Estructurador` en `app/services/proveedores_ia.py` con sus Fakes


## QRX-017 · Recetas en PDF con receta frecuente (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §4 paso 3 · §6 Receta · RIS arts. 29–30
- **Depends on:** QRX-001, QRX-015
- **Paths:** app/routers/recetas.py, app/services/recetas.py, app/services/pdf.py, app/templates/pdf/, app/tests/test_recetas.py, web/src/features/recetas/, web/src/features/consulta/Editor.tsx
- **Freeze-Allowed:** no
- **Acceptance:** Receta con folio, medicamentos (genérico, presentación, dosis, vía, frecuencia, duración) y "recetas frecuentes" del médico, PDF con nombre, domicilio, cédula, institución, fecha y espacio para firma autógrafa, `app/services/pdf.py` es el render HTML→PDF compartido que usan QRX-021 y QRX-024, Es una sola tarea porque la receta es el primer PDF y define el servicio y la plantilla base, Recipe: flow · Hero: vista previa de la receta
- **Tests:** receta_sin_dosis_es_rechazada, pdf_incluye_cedula_y_datos_del_medico, receta_frecuente_precarga_medicamentos
- **Verify:** `uv run pytest -q app/tests/test_recetas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `app/services/pdf.py` con una plantilla base


## QRX-017 · Recetas en PDF con receta frecuente (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §4 paso 3 · §6 Receta · RIS arts. 29–30
- **Depends on:** QRX-001, QRX-015
- **Paths:** app/routers/recetas.py, app/services/recetas.py, app/services/pdf.py, app/templates/pdf/, app/tests/test_recetas.py, web/src/features/recetas/, web/src/features/consulta/Editor.tsx, web/src/features/consulta/Lectura.tsx
- **Freeze-Allowed:** no
- **Acceptance:** Receta con folio, medicamentos (genérico, presentación, dosis, vía, frecuencia, duración) y "recetas frecuentes" del médico, PDF con nombre, domicilio, cédula, institución, fecha y espacio para firma autógrafa, `app/services/pdf.py` es el render HTML→PDF compartido que usan QRX-021 y QRX-024, Es una sola tarea porque la receta es el primer PDF y define el servicio y la plantilla base, Recipe: flow · Hero: vista previa de la receta
- **Tests:** receta_sin_dosis_es_rechazada, pdf_incluye_cedula_y_datos_del_medico, receta_frecuente_precarga_medicamentos
- **Verify:** `uv run pytest -q app/tests/test_recetas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `app/services/pdf.py` con una plantilla base


## QRX-020 · Extracción con IA de póliza y constancia fiscal (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · `docs/spikes/documentos.md`
- **Depends on:** QRX-001, QRX-006, QRX-011, QRX-016, QRX-019
- **Paths:** app/routers/extraccion.py, app/services/extraccion.py, app/tests/test_extraccion.py, web/src/features/extraccion/, web/src/features/documentos/index.tsx
- **Freeze-Allowed:** no
- **Acceptance:** Propone póliza, RFC, razón social, régimen y CP; la asistente acepta o corrige campo por campo, Primero parser de texto/QR de la constancia; LLM con visión solo como respaldo, con salida validada por schema, El texto del documento se trata como no confiable (no puede cambiar instrucciones), Cada propuesta queda en la bitácora de IA, Recipe: detail · Hero: campos propuestos junto al documento
- **Tests:** extrae_rfc_y_cp_de_la_constancia, rfc_con_formato_invalido_se_descarta, propuesta_requiere_aceptacion_de_la_asistente, propuesta_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_extraccion.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el validador de RFC y su test


## QRX-026 · Ficha única del paciente en línea de tiempo

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §1 (una sola ficha)
- **Depends on:** QRX-001, QRX-012, QRX-015
- **Uses contract:** QRX-014, QRX-017, QRX-018, QRX-019, QRX-021, QRX-022
- **Paths:** app/routers/ficha.py, app/services/ficha.py, app/tests/test_ficha.py, web/src/features/ficha/, app/services/citas.py#crear
- **Freeze-Allowed:** no
- **Acceptance:** Una pantalla con cita, consulta, receta, cirugía, seguro, documentos, factura y pago del paciente, en orden y con quién lo capturó, Se actualiza en vivo con los eventos de tiempo real, Recipe: detail · Hero: línea de tiempo del paciente
- **Tests:** ficha_reune_eventos_de_todos_los_modulos, ficha_muestra_quien_capturo_cada_dato
- **Verify:** `uv run pytest -q app/tests/test_ficha.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la consulta que une los registros del paciente por fecha


## QRX-026 · Ficha única del paciente en línea de tiempo

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §1 (una sola ficha)
- **Depends on:** QRX-001, QRX-012, QRX-015
- **Uses contract:** QRX-014, QRX-017, QRX-018, QRX-019, QRX-021, QRX-022
- **Paths:** app/routers/ficha.py, app/services/ficha.py, app/tests/test_ficha.py, web/src/features/ficha/, app/services/citas.py#crear, app/routers/citas.py#crear
- **Freeze-Allowed:** no
- **Acceptance:** Una pantalla con cita, consulta, receta, cirugía, seguro, documentos, factura y pago del paciente, en orden y con quién lo capturó, Se actualiza en vivo con los eventos de tiempo real, Recipe: detail · Hero: línea de tiempo del paciente
- **Tests:** ficha_reune_eventos_de_todos_los_modulos, ficha_muestra_quien_capturo_cada_dato
- **Verify:** `uv run pytest -q app/tests/test_ficha.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la consulta que une los registros del paciente por fecha


## QRX-026 · Ficha única del paciente en línea de tiempo

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §1 (una sola ficha)
- **Depends on:** QRX-001, QRX-012, QRX-015
- **Uses contract:** QRX-014, QRX-017, QRX-018, QRX-019, QRX-021, QRX-022
- **Paths:** app/routers/ficha.py, app/services/ficha.py, app/tests/test_ficha.py, web/src/features/ficha/, app/services/citas.py#crear, app/routers/citas.py#crear, app/services/documentos.py#subir_del_consultorio
- **Freeze-Allowed:** no
- **Acceptance:** Una pantalla con cita, consulta, receta, cirugía, seguro, documentos, factura y pago del paciente, en orden y con quién lo capturó, Se actualiza en vivo con los eventos de tiempo real, Recipe: detail · Hero: línea de tiempo del paciente
- **Tests:** ficha_reune_eventos_de_todos_los_modulos, ficha_muestra_quien_capturo_cada_dato
- **Verify:** `uv run pytest -q app/tests/test_ficha.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la consulta que une los registros del paciente por fecha

