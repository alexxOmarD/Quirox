# TASKS · Quirox · backlog v1

El estado vive en la rama `claims` (`uak status`); este archivo solo tiene tareas. IDs `QRX-NNN`. Prioridad `P0/P1/P2`.
Fuente: `IDEA.md` (producto real, modo marathon). Stack decidido: FastAPI + PostgreSQL + React/Vite (PWA). Equipo: 2 personas, 1–2 agentes cada una.

Supuestos del plan:
- El anexo `Quirox_idea_v4.md` no estaba disponible: permisos y reglas de módulos se infieren solo de `IDEA.md`. Cuando llegue, se revisa el plan por PR.
- Toda dependencia externa (transcripción, LLM, visión, correo, reloj) va detrás de una interfaz con un Fake con estado: ninguna tarea de producto espera una llave de API.
- La migración inicial de todas las entidades de §6 la escribe QRX-007 (una sola cadena de Alembic). Los cambios de esquema posteriores son un PR por migración, pidiéndolo al dueño de `migrations/`.
- Los modelos y routers se descubren solos (`app/models/`, `app/routers/`): `app/main.py` no se vuelve punto de conflicto.
- Montos siempre en centavos (enteros). El LLM nunca calcula montos, saldos, disponibilidad ni diagnósticos.

## QRX-001 · Esqueleto que arranca, prueba y se despliega

- **Type:** setup
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §5 · §7
- **Depends on:** None
- **Paths:** pyproject.toml, uv.lock, .python-version, app/__init__.py, app/main.py, app/config.py, app/db.py, app/routers/__init__.py, app/services/__init__.py, app/models/__init__.py, app/tests/__init__.py, app/tests/conftest.py, app/tests/test_health.py, alembic.ini, migrations/env.py, migrations/script.py.mako, docker-compose.yml, Dockerfile, render.yaml, .env.example, web/package.json, web/package-lock.json, web/vite.config.ts, web/index.html, web/tsconfig.json, web/tsconfig.app.json, web/tsconfig.node.json, web/eslint.config.js, web/src/main.tsx, web/src/App.tsx, web/src/index.css, web/src/lib/api.ts, web/src/vite-env.d.ts, .github/workflows/ci.yml, .uak/bin/smoke-project, .uak/bin/.smoke-project.provenance, docs/adr/0001-stack.md, docs/runbook.md, README.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Backend con uv: fastapi, uvicorn, pydantic-settings, sqlalchemy 2, alembic, psycopg, python-multipart, httpx, anthropic, un render HTML→PDF y sus dependencias de desarrollo (pytest, ruff, playwright), todo agregado de una vez
  - `docker compose up db` levanta PostgreSQL 16; los tests de integración corren contra ese Postgres, nunca SQLite
  - `GET /api/health` responde `{"status":"ok"}` y `GET /api/ready` responde 503 si la base no contesta
  - `app/models/` y `app/routers/` se descubren automáticamente
  - Frontend Vite + React + TS + Tailwind v4 compila; `vite-plugin-pwa` instalado (la configuración fina es QRX-027)
  - Dockerfile y Blueprint de Render generados via `uak deploy --write`; CI corre ruff, pytest con servicio Postgres y build del frontend
  - Smoke del producto generado via `uak init-smoke` y el comando de STACK.md; después, al correr (run) `uak start` ya no aparece la nota de smoke
  - Es una sola tarea porque son los archivos de arranque que solo se escriben una vez (lockfiles, entrada, config, CI, deploy) y nadie más puede avanzar sin ellos
  - ADR 0001 registra el stack y por qué
- **Tests:** health_responde_ok, ready_responde_503_sin_base_de_datos, ready_responde_200_con_base_de_datos
- **Verify:** `uv run pytest -q app/tests/test_health.py && npm --prefix web run build`
- **Next step:** seguir `.uak/stacks/fastapi-react/STACK.md` y agregar `app/db.py` con el engine de SQLAlchemy leído de `DATABASE_URL`

## QRX-002 · Spec 001: acceso, roles y aislamiento por consultorio

- **Type:** docs
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §6 (Consultorio, Usuario) · §9 ética · `docs/specs/001-acceso/`
- **Depends on:** None
- **Paths:** docs/specs/001-acceso/, docs/adr/0002-autenticacion.md, docs/adr/0003-aislamiento-por-consultorio.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - `spec.md` con criterios EARS para login, sesión, roles médico/asistente, invitación de usuarios y acceso del paciente por liga con token
  - `plan.md` con modelo de amenazas STRIDE completo (suplantación, fuga entre consultorios, robo de sesión, escalamiento de rol)
  - ADR de sesión por cookie `HttpOnly`/`Secure`/`SameSite` y ADR de aislamiento (filtro por `consultorio_id` en servicios + Row Level Security de PostgreSQL)
  - Matriz de permisos por rol y por recurso
- **Test-First:** no (es una especificación; sus criterios se vuelven los Tests de QRX-009)
- **Verify:** `test -s docs/specs/001-acceso/spec.md && test -s docs/specs/001-acceso/plan.md && grep -q STRIDE docs/specs/001-acceso/plan.md`
- **Next step:** copiar `.uak/templates/specs/spec.md` y `plan.md` a `docs/specs/001-acceso/` con `/uak-spec`

## QRX-003 · Spec 002: expediente, documentos del paciente e IA

- **Type:** docs
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §4 pasos 3 y 5 · §5 · §7 · §9 · `docs/specs/002-expediente-ia/`
- **Depends on:** None
- **Paths:** docs/specs/002-expediente-ia/, docs/adr/0004-almacenamiento-de-archivos.md, docs/adr/0005-proveedores-de-ia.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Criterios EARS de nota clínica (NOM-004: firma, adendas, nada se edita tras firmar), receta (RIS arts. 29–30) y subida de documentos
  - STRIDE para subidas (tipo y tamaño de archivo, escaneo, liga con vencimiento) y para el LLM (salida no confiable validada con schema, inyección de prompt desde documentos, datos de salud enviados a terceros)
  - Regla escrita: la IA solo propone borradores; nunca calcula montos ni sugiere diagnósticos o dosis; todo queda en la bitácora
  - Aviso de privacidad y consentimiento según LFPDPPP 2025
- **Test-First:** no (es una especificación; sus criterios se vuelven Tests de QRX-015, QRX-016, QRX-019 y QRX-020)
- **Verify:** `test -s docs/specs/002-expediente-ia/spec.md && grep -q STRIDE docs/specs/002-expediente-ia/plan.md`
- **Next step:** `/uak-spec` para `docs/specs/002-expediente-ia/`

## QRX-004 · Spec 003: cargos, pagos, caja y aseguradoras

- **Type:** docs
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §4 pasos 5 y 6 · §5 · `docs/specs/003-cobros/`
- **Depends on:** None
- **Paths:** docs/specs/003-cobros/, docs/adr/0006-libro-de-cargos.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Criterios EARS del libro (cargo, línea, pago aplicado, saldo = cargos − pagos aplicados), anticipos, parcialidades, pagos duplicados, corte por forma de pago
  - Máquina de estados del trámite (borrador → documentos pendientes → enviado → en revisión → autorizado/rechazado → pagado → cerrado) y reparto `autorizado − deducible − coaseguro`
  - STRIDE: alteración de montos, repudio de quién cobró, idempotencia de pagos
  - Tabla de casos numéricos de ejemplo que QRX-022 y QRX-023 usarán como pruebas
- **Test-First:** no (es una especificación; sus casos numéricos se vuelven los Tests de QRX-021, QRX-022 y QRX-023)
- **Verify:** `test -s docs/specs/003-cobros/spec.md && grep -q STRIDE docs/specs/003-cobros/plan.md`
- **Next step:** `/uak-spec` para `docs/specs/003-cobros/`

## QRX-005 · Spike: dictado en español → nota estructurada

- **Type:** spike
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §4 paso 3 · §5 validación · §7
- **Depends on:** None
- **Paths:** spikes/dictado/, docs/spikes/dictado.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Script autónomo (dependencias inline PEP 723) que transcribe un audio de ~20 s y lo convierte en JSON de nota (signos vitales, observaciones, diagnóstico, plan) validado contra un schema
  - Compara al menos 2 opciones de transcripción y 1 LLM con salida estructurada; reporta latencia, costo por consulta y campos inventados en 5 dictados sintéticos
  - Recomendación escrita en `docs/spikes/dictado.md`; ningún secreto en el repo
- **Test-First:** no (spike exploratorio; el resultado es una recomendación)
- **Verify:** `test -s docs/spikes/dictado.md`
- **Next step:** escribir 5 dictados sintéticos de prueba en `spikes/dictado/casos/`

## QRX-006 · Spike: póliza y constancia fiscal → campos

- **Type:** spike
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §4 paso 5 · §5 validación · §7
- **Depends on:** None
- **Paths:** spikes/documentos/, docs/spikes/documentos.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Script autónomo que extrae RFC, razón social, CP y régimen de una constancia de situación fiscal (primero texto/QR, LLM con visión solo si falla) y número de póliza de una póliza
  - Mide exactitud por campo en al menos 5 documentos ficticios; reporta costo y latencia
  - Recomendación escrita en `docs/spikes/documentos.md`
- **Test-First:** no (spike exploratorio; el resultado es una recomendación)
- **Verify:** `test -s docs/spikes/documentos.md`
- **Next step:** generar 5 constancias y pólizas ficticias en `spikes/documentos/casos/`

## QRX-007 · Contrato: schemas, modelos, migración inicial y datos semilla

- **Type:** contract
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §6
- **Depends on:** QRX-001
- **Paths:** app/schemas/, app/models/, migrations/versions/, app/fixtures/, app/tests/test_contrato.py, docs/contracts/api.md, docs/contracts/eventos.md, web/src/lib/types.ts
- **Freeze-Allowed:** no
- **Acceptance:**
  - Schemas Pydantic y modelos SQLAlchemy de todas las entidades de IDEA.md §6, cada tabla con `consultorio_id`
  - Una migración inicial reversible (upgrade y downgrade) con la restricción `EXCLUDE USING gist` de citas por médico
  - Montos como enteros en centavos; ningún campo de dinero en float
  - Datos semilla ficticios del caso de referencia (paciente AXA, colecistectomía) cargables con un comando
  - Catálogo de eventos de tiempo real (`solicitud.creada`, `cita.creada`, `cirugia.registrada`, `pendiente.creado`, `documento.recibido`, `pago.registrado`) con su payload en `docs/contracts/eventos.md`
  - Tipos TypeScript equivalentes en `web/src/lib/types.ts`
  - Es una sola tarea porque schemas, modelos y la migración inicial deben coincidir campo por campo y Alembic necesita una sola cadena
- **Tests:** migracion_sube_y_baja_sin_errores, base_rechaza_dos_citas_empalmadas_del_mismo_medico, montos_se_guardan_como_enteros_en_centavos, datos_semilla_cargan_el_caso_de_referencia
- **Verify:** `uv run pytest -q app/tests/test_contrato.py`
- **Next step:** escribir `app/models/base.py` con la columna `consultorio_id` común y luego `alembic revision`

## QRX-008 · Bloqueo de diseño: dirección visual, kit de UI y shell

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §0 (tema claro, calendario como pantalla principal, animaciones 150–250 ms, responsive, PWA)
- **Depends on:** QRX-001
- **Paths:** web/DESIGN.md, web/src/index.css, web/src/lib/ui/, web/src/App.tsx, web/public/design-lock/, web/package.json, web/package-lock.json
- **Freeze-Allowed:** no
- **Acceptance:**
  - Correr `/uak-design-lock`: 3 direcciones con capturas y la persona elige una (la dirección no se escribe aquí)
  - `web/DESIGN.md` con la tabla de recetas por pantalla, tokens en `index.css`, kit de UI en `lib/ui/` y shell con navegación para celular y computadora
  - Tres pantallas bloqueadas: calendario de la asistente, nota de consulta en celular y ficha del paciente
  - `prefers-reduced-motion` respetado; contraste WCAG 2.2 AA
- **Test-First:** no (bloqueo de diseño; lo verifica design-lint y las capturas)
- **Verify:** `test -s web/DESIGN.md && ls web/public/design-lock/screens/*-1280.png && bash .uak/bin/uak lint`
- **Next step:** reunir 2–3 productos de referencia del cliente y correr `/uak-design-lock`

## QRX-009 · Acceso: login, roles y aislamiento por consultorio

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** `docs/specs/001-acceso/`
- **Depends on:** QRX-001, QRX-002, QRX-007
- **Uses contract:** QRX-008
- **Paths:** app/routers/auth.py, app/services/auth.py, app/services/permisos.py, app/deps.py, app/tests/test_auth.py, app/tests/test_aislamiento.py, web/src/features/login/, migrations/versions/, app/main.py, app/db.py, app/config.py, app/tests/test_health.py, .env.example, docs/runbook.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Login con correo y contraseña (hash argon2 o bcrypt), sesión en cookie `HttpOnly`, `Secure`, `SameSite=Lax`, logout que la invalida
  - Dependencias `usuario_actual` y `consultorio_actual` en `app/deps.py` que el resto de los routers usan
  - Un usuario de un consultorio nunca lee ni escribe datos de otro (filtro en servicios + RLS)
  - Permisos por rol según la matriz de la spec 001; límite de intentos de login
  - Solo el autor firma su nota (criterio R5); las invitaciones y la administración de usuarios son QRX-032
  - Migración propia: funciones `SECURITY DEFINER` para todo lo previo a la sesión (también invitación y liga) y políticas `TO quirox_auth` (ADR 0003)
  - La aplicación se conecta como `quirox_app` y las migraciones con el dueño de las tablas; `/api/ready` responde 503 si el rol evade RLS (criterio C4)
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Sesión, permisos y aislamiento van en una sola tarea porque se prueban juntos: separarlos deja huecos de seguridad entre tareas
- **Tests:** login_correcto_crea_sesion, login_con_contrasena_incorrecta_no_crea_sesion, login_no_revela_si_el_correo_existe, demasiados_intentos_bloquean_temporalmente, limite_por_ip_frena_el_rociado_de_contrasenas, techo_por_cuenta_demora_sin_bloquear, contrasena_se_guarda_como_hash, bloqueo_de_una_ip_no_bloquea_otra, contrasena_corta_se_rechaza, sin_sesion_responde_401, logout_invalida_la_sesion, sesion_expirada_se_rechaza, cambiar_contrasena_cierra_las_demas_sesiones, cambiar_contrasena_exige_la_actual, escritura_de_otro_origen_se_rechaza, usuario_tiene_un_rol_y_un_consultorio, asistente_no_puede_firmar_notas, permisos_por_rol_siguen_la_matriz, rol_y_consultorio_no_se_toman_del_cliente, todo_endpoint_declara_permiso, solo_el_autor_firma_su_nota, usuario_no_ve_pacientes_de_otro_consultorio, referencia_a_otro_consultorio_se_rechaza, rls_oculta_filas_sin_filtro_en_el_servicio, sin_consultorio_fijado_no_hay_filas, ready_falla_si_el_rol_de_la_base_evade_rls
- **Verify:** `uv run pytest -q app/tests/test_auth.py app/tests/test_aislamiento.py app/tests/test_health.py`
- **Next step:** escribir los tests de aislamiento con dos consultorios en `conftest`

## QRX-010 · Tiempo real: eventos por WebSocket con respaldo por sondeo

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §5 tiempo real · `docs/contracts/eventos.md`
- **Depends on:** QRX-001, QRX-007
- **Uses contract:** QRX-009
- **Paths:** app/routers/tiempo_real.py, app/services/tiempo_real.py, app/tests/test_tiempo_real.py, web/src/lib/realtime.ts
- **Freeze-Allowed:** no
- **Acceptance:**
  - `publicar(evento)` envía el evento solo a los usuarios conectados del mismo consultorio
  - WebSocket autenticado con la sesión; sin sesión se rechaza
  - Si el WebSocket cae, el cliente sondea `GET /api/eventos?desde=` cada 2 s y se reconecta solo
  - Funciona con más de un proceso (los eventos pasan por PostgreSQL LISTEN/NOTIFY, no por memoria)
- **Tests:** evento_llega_a_usuarios_del_mismo_consultorio, evento_no_llega_a_otro_consultorio, websocket_sin_sesion_es_rechazado, sondeo_devuelve_eventos_desde_un_cursor
- **Verify:** `uv run pytest -q app/tests/test_tiempo_real.py`
- **Next step:** escribir `app/services/tiempo_real.py` con la función `publicar` y un Fake para pruebas

## QRX-011 · Bitácora de auditoría y de sugerencias de IA

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §6 (Bitácora, SolicitudIA) · §9 ética
- **Depends on:** QRX-001, QRX-007
- **Uses contract:** QRX-009
- **Paths:** app/services/bitacora.py, app/routers/bitacora.py, app/tests/test_bitacora.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - `registrar(quien, que, recurso)` y `registrar_ia(funcion, sugerencia, resultado)` con resultado aceptada/editada/descartada
  - La bitácora es de solo agregar: no hay endpoint para editar ni borrar
  - Ningún dato de salud en los logs de la aplicación (solo IDs)
- **Tests:** registra_quien_hizo_que_y_cuando, sugerencia_de_ia_guarda_su_resultado, bitacora_no_se_puede_modificar
- **Verify:** `uv run pytest -q app/tests/test_bitacora.py`
- **Next step:** escribir `registrar` en `app/services/bitacora.py`

## QRX-012 · Pacientes: alta, búsqueda y datos clínicos base

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §6 (Paciente)
- **Depends on:** QRX-001, QRX-007, QRX-008, QRX-009
- **Paths:** app/routers/pacientes.py, app/services/pacientes.py, app/tests/test_pacientes.py, web/src/features/pacientes/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Alta, edición y búsqueda por nombre o teléfono (paginada); alergias y antecedentes visibles siempre en la ficha
  - Detección de posible duplicado por teléfono antes de crear
  - Recipe: list · Hero: buscador de pacientes
  - Estados vacío, cargando, error y sin permiso
- **Tests:** crea_paciente_con_datos_minimos, busca_paciente_por_telefono, avisa_posible_duplicado_por_telefono, lista_de_pacientes_esta_paginada
- **Verify:** `uv run pytest -q app/tests/test_pacientes.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir los tests de `app/tests/test_pacientes.py`

## QRX-013 · Solicitudes de cita desde la web del doctor (paso 1)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 1
- **Depends on:** QRX-001, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012
- **Paths:** app/routers/solicitudes.py, app/services/solicitudes.py, app/tests/test_solicitudes.py, web/src/features/solicitudes/, web/src/features/formulario-publico/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Formulario público (nombre, teléfono, motivo, aseguradora) con aviso de privacidad y consentimiento obligatorio
  - Crea la solicitud con folio consecutivo `SOL-000123` por consultorio y publica `solicitud.creada`
  - Al enviar, abre una liga `wa.me` con el mensaje estructurado y el folio
  - La bandeja de la asistente muestra la tarjeta al instante; límite de envíos por IP y captcha invisible o señuelo anti-bots
  - Recipe: list · Hero: bandeja de solicitudes
- **Tests:** crea_solicitud_con_folio_consecutivo, rechaza_solicitud_sin_consentimiento, publica_evento_solicitud_creada, liga_whatsapp_incluye_el_folio, limita_envios_repetidos_desde_la_misma_ip
- **Verify:** `uv run pytest -q app/tests/test_solicitudes.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el generador de folio en `app/services/solicitudes.py`

## QRX-014 · Agenda sin empalmes con arrastrar y soltar (paso 2)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 2 · §5 agenda
- **Depends on:** QRX-001, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012, QRX-013
- **Paths:** app/routers/citas.py, app/services/citas.py, app/tests/test_citas.py, web/src/features/calendario/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Calendario como pantalla principal (día y semana), por médico y sede
  - Arrastrar una solicitud a un hueco crea paciente (o lo liga) y cita "por confirmar"; un horario ocupado se rechaza en la base y en la UI
  - Confirmar, reprogramar y cancelar cita; publica `cita.creada`
  - Recipe: dashboard · Hero: calendario
- **Tests:** convierte_solicitud_en_paciente_y_cita, rechaza_cita_empalmada, permite_cita_que_empieza_cuando_otra_termina, reprogramar_respeta_empalmes
- **Verify:** `uv run pytest -q app/tests/test_citas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el test de empalme `[inicio, fin)` contra Postgres

## QRX-015 · Consulta: nota clínica, IMC y firma (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 3 · `docs/specs/002-expediente-ia/`
- **Depends on:** QRX-001, QRX-003, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-012, QRX-014
- **Paths:** app/routers/consultas.py, app/services/consultas.py, app/tests/test_consultas.py, web/src/features/consulta/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Nota por secciones (signos vitales, observaciones, exploración, diagnósticos, plan) capturable a mano desde el celular
  - IMC calculado por código (peso / talla²), nunca por el LLM
  - Solo el médico firma; una nota firmada no se edita, solo recibe adendas con autor y fecha
  - Recipe: flow · Hero: nota de consulta
- **Tests:** calcula_imc_con_peso_y_talla, solo_el_medico_puede_firmar, nota_firmada_no_se_puede_editar, adenda_queda_ligada_a_la_nota_firmada
- **Verify:** `uv run pytest -q app/tests/test_consultas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `calcular_imc` y su test

## QRX-016 · Dictado por voz que llena la nota (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 3 · §5 · `docs/spikes/dictado.md`
- **Depends on:** QRX-001, QRX-005, QRX-011, QRX-015
- **Paths:** app/routers/dictado.py, app/services/dictado.py, app/services/proveedores_ia.py, app/tests/test_dictado.py, web/src/features/dictado/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Grabar en el celular, transcribir y proponer la nota por secciones como borrador; el médico acepta, edita o descarta
  - La salida del LLM se valida contra el schema de Consulta; un campo que no viene en el dictado queda vacío, nunca se inventa
  - Interfaces de transcripción y LLM con Fakes; si el proveedor falla, el audio se guarda y se puede capturar a mano
  - Cada sugerencia queda en la bitácora de IA con su resultado
  - Recipe: flow · Hero: botón de dictado
- **Tests:** dictado_llena_signos_vitales_del_audio, campo_no_dictado_queda_vacio, salida_invalida_del_llm_se_rechaza, falla_del_proveedor_guarda_el_audio_para_reintentar, sugerencia_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_dictado.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** definir las interfaces `Transcriptor` y `Estructurador` en `app/services/proveedores_ia.py` con sus Fakes

## QRX-017 · Recetas en PDF con receta frecuente (paso 3)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §4 paso 3 · §6 Receta · RIS arts. 29–30
- **Depends on:** QRX-001, QRX-015
- **Paths:** app/routers/recetas.py, app/services/recetas.py, app/services/pdf.py, app/templates/pdf/, app/tests/test_recetas.py, web/src/features/recetas/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Receta con folio, medicamentos (genérico, presentación, dosis, vía, frecuencia, duración) y "recetas frecuentes" del médico
  - PDF con nombre, domicilio, cédula, institución, fecha y espacio para firma autógrafa
  - `app/services/pdf.py` es el render HTML→PDF compartido que usan QRX-021 y QRX-024
  - Es una sola tarea porque la receta es el primer PDF y define el servicio y la plantilla base
  - Recipe: flow · Hero: vista previa de la receta
- **Tests:** receta_sin_dosis_es_rechazada, pdf_incluye_cedula_y_datos_del_medico, receta_frecuente_precarga_medicamentos
- **Verify:** `uv run pytest -q app/tests/test_recetas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `app/services/pdf.py` con una plantilla base

## QRX-018 · Registro de cirugía o urgencia desde el celular y pendientes (paso 4)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 4
- **Depends on:** QRX-001, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012
- **Paths:** app/routers/cirugias.py, app/services/cirugias.py, app/routers/pendientes.py, app/services/pendientes.py, app/tests/test_cirugias.py, web/src/features/cirugias/, web/src/features/pendientes/
- **Freeze-Allowed:** no
- **Acceptance:**
  - "+ Registrar cirugía/urgencia" en un toque desde el celular: procedimiento, hospital, fecha, equipo, aseguradora
  - Crea automáticamente los pendientes de la asistente (pedir documentos de la aseguradora, preparar informe médico, registrar honorarios) y publica `cirugia.registrada` y `pendiente.creado`
  - La cirugía aparece en el calendario
  - Es una sola tarea porque registrar la cirugía y crear sus pendientes es una sola acción del médico
  - Recipe: flow · Hero: botón de registrar cirugía
- **Tests:** registrar_cirugia_crea_pendientes_de_la_asistente, cirugia_con_aseguradora_pide_sus_documentos, publica_evento_cirugia_registrada, pendiente_se_marca_como_hecho
- **Verify:** `uv run pytest -q app/tests/test_cirugias.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir las reglas de pendientes por tipo de cirugía en `app/services/pendientes.py`

## QRX-019 · Liga de documentos y expediente del paciente (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · `docs/specs/002-expediente-ia/`
- **Depends on:** QRX-001, QRX-003, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012
- **Paths:** app/routers/documentos.py, app/services/documentos.py, app/services/almacenamiento.py, app/tests/test_documentos.py, web/src/features/documentos/, web/src/features/liga-paciente/
- **Freeze-Allowed:** no
- **Acceptance:**
  - La asistente genera una liga con token de un solo paciente y vencimiento; el paciente sube fotos o PDFs sin cuenta
  - Solo tipos y tamaños permitidos; el archivo nunca se sirve desde una URL pública sin firma
  - Los archivos caen en el expediente como "por revisar"; la asistente los confirma
  - Interfaz de almacenamiento con Fake (disco local en desarrollo)
  - Es una sola tarea porque la liga, la subida y el almacenamiento comparten el mismo control de acceso
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Recipe: detail · Hero: expediente de documentos
- **Tests:** liga_vencida_rechaza_la_subida, liga_de_un_paciente_no_sube_a_otro, rechaza_archivo_de_tipo_no_permitido, documento_subido_queda_por_revisar
- **Verify:** `uv run pytest -q app/tests/test_documentos.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la generación y validación del token de la liga

## QRX-020 · Extracción con IA de póliza y constancia fiscal (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · `docs/spikes/documentos.md`
- **Depends on:** QRX-001, QRX-006, QRX-011, QRX-016, QRX-019
- **Paths:** app/routers/extraccion.py, app/services/extraccion.py, app/tests/test_extraccion.py, web/src/features/extraccion/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Propone póliza, RFC, razón social, régimen y CP; la asistente acepta o corrige campo por campo
  - Primero parser de texto/QR de la constancia; LLM con visión solo como respaldo, con salida validada por schema
  - El texto del documento se trata como no confiable (no puede cambiar instrucciones)
  - Cada propuesta queda en la bitácora de IA
  - Recipe: detail · Hero: campos propuestos junto al documento
- **Tests:** extrae_rfc_y_cp_de_la_constancia, rfc_con_formato_invalido_se_descarta, propuesta_requiere_aceptacion_de_la_asistente, propuesta_se_registra_en_bitacora
- **Verify:** `uv run pytest -q app/tests/test_extraccion.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el validador de RFC y su test

## QRX-021 · Trámite de aseguradora: estados, checklist e informe médico (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · §5 máquina de estados · `docs/specs/003-cobros/`
- **Depends on:** QRX-001, QRX-004, QRX-007, QRX-008, QRX-009, QRX-017
- **Uses contract:** QRX-018, QRX-019
- **Paths:** app/routers/tramites.py, app/services/tramites.py, app/tests/test_tramites.py, web/src/features/tramites/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Máquina de estados de la spec 003; una transición inválida se rechaza y cada cambio queda en el historial
  - Checklist de pago directo AXA (informe médico, solicitud, estudios con interpretación) que marca qué falta
  - Informe médico prellenado desde el expediente, en PDF
  - Reparto: aseguradora paga `autorizado − deducible − coaseguro`; el paciente, el resto (en centavos)
  - Alertas por temporizador cuando un trámite lleva demasiado tiempo en un estado
  - Recipe: detail · Hero: checklist del trámite
- **Tests:** transicion_invalida_se_rechaza, checklist_axa_marca_documentos_faltantes, reparto_separa_aseguradora_y_paciente, informe_medico_se_prellena_del_expediente
- **Verify:** `uv run pytest -q app/tests/test_tramites.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la tabla de transiciones permitidas en `app/services/tramites.py`

## QRX-022 · Libro de cargos y pagos (paso 6)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 6 · §5 libro · `docs/specs/003-cobros/`
- **Depends on:** QRX-001, QRX-004, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-015, QRX-018
- **Paths:** app/routers/cobros.py, app/services/libro.py, app/tests/test_libro.py, web/src/features/cobros/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Cargos con origen (consulta o cirugía), líneas, responsable (paciente o aseguradora) y pagos aplicados a líneas
  - Saldo = cargos − pagos aplicados, todo en centavos; un pago duplicado (misma referencia) no se aplica dos veces
  - Anticipos y parcialidades según los casos numéricos de la spec 003; publica `pago.registrado`
  - Recipe: detail · Hero: saldo del paciente
- **Tests:** saldo_es_cargos_menos_pagos_aplicados, pago_duplicado_no_se_aplica_dos_veces, anticipo_se_aplica_al_primer_cargo, parcialidades_dejan_saldo_correcto, deducible_lo_paga_el_paciente
- **Verify:** `uv run pytest -q app/tests/test_libro.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir los casos numéricos de la spec 003 como tests de `app/services/libro.py`

## QRX-023 · Caja y corte diario por forma de pago (paso 6)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §4 paso 6 · §5 corte
- **Depends on:** QRX-001, QRX-022
- **Paths:** app/routers/caja.py, app/services/caja.py, app/tests/test_caja.py, web/src/features/caja/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Apertura con fondo, movimientos del día y corte que compara esperado vs contado por forma de pago
  - La diferencia se muestra y se registra quién cerró; un corte cerrado no se modifica
  - Recipe: dashboard · Hero: corte del día
- **Tests:** corte_cuadra_por_forma_de_pago, diferencia_se_reporta_en_centavos, corte_cerrado_no_se_modifica
- **Verify:** `uv run pytest -q app/tests/test_caja.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el cálculo de esperado por forma de pago

## QRX-024 · Historial clínico en PDF (paso 6)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §4 paso 6 · NOM-004
- **Depends on:** QRX-001, QRX-015, QRX-017
- **Paths:** app/routers/historial.py, app/services/historial.py, app/tests/test_historial.py, web/src/features/historial/
- **Freeze-Allowed:** no
- **Acceptance:**
  - PDF con datos del paciente, alergias, notas firmadas con sus adendas, recetas y cirugías en orden cronológico
  - Solo usuarios del consultorio; la descarga queda en la bitácora
  - Recipe: detail · Hero: botón de descargar historial
- **Tests:** historial_incluye_notas_firmadas_y_adendas, historial_respeta_orden_cronologico, otro_consultorio_no_descarga_el_historial
- **Verify:** `uv run pytest -q app/tests/test_historial.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la consulta que reúne el historial del paciente

## QRX-025 · Prueba de punta a punta del caso de referencia

- **Type:** integration
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §3 · §4 · §8
- **Depends on:** QRX-001, QRX-013, QRX-014, QRX-016, QRX-017, QRX-018, QRX-020, QRX-021, QRX-023, QRX-024
- **Paths:** e2e/, app/tests/test_caso_referencia.py, docs/runbook.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Playwright recorre los pasos 1–6 con el paciente ficticio AXA en dos contextos (celular y computadora) y comprueba que lo de uno aparece en el otro
  - Al final el saldo es $0 y el corte cuadra
  - Corre en CI contra Postgres real; el runbook explica cómo correrla
- **Tests:** caso_axa_recorre_los_seis_pasos, tarjeta_de_solicitud_aparece_en_la_bandeja_al_instante, saldo_final_es_cero_y_el_corte_cuadra
- **Verify:** `uv run pytest -q app/tests/test_caso_referencia.py`
- **Next step:** escribir el test de Playwright del paso 1 con dos contextos de navegador

## QRX-026 · Ficha única del paciente en línea de tiempo

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §1 (una sola ficha)
- **Depends on:** QRX-001, QRX-012, QRX-015
- **Uses contract:** QRX-014, QRX-017, QRX-018, QRX-019, QRX-021, QRX-022
- **Paths:** app/routers/ficha.py, app/services/ficha.py, app/tests/test_ficha.py, web/src/features/ficha/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Una pantalla con cita, consulta, receta, cirugía, seguro, documentos, factura y pago del paciente, en orden y con quién lo capturó
  - Se actualiza en vivo con los eventos de tiempo real
  - Recipe: detail · Hero: línea de tiempo del paciente
- **Tests:** ficha_reune_eventos_de_todos_los_modulos, ficha_muestra_quien_capturo_cada_dato
- **Verify:** `uv run pytest -q app/tests/test_ficha.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la consulta que une los registros del paciente por fecha

## QRX-027 · PWA instalable y avisos push

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §0 · §7 (correo y push)
- **Depends on:** QRX-001, QRX-008, QRX-010
- **Paths:** web/public/manifest.webmanifest, web/public/icons/, web/src/sw.ts, web/src/features/avisos/, app/routers/push.py, app/services/push.py, app/tests/test_push.py, app/models/avisos.py, app/models/__init__.py, migrations/versions/, web/vite.config.ts, web/index.html, app/config.py, app/main.py, .env.example, docs/runbook.md, docs/contracts/eventos.md, app/services/permisos.py, docs/specs/001-acceso/permisos.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - La app se instala en iPhone y Android y abre en el calendario
  - El médico recibe un push cuando la asistente necesita algo, y la asistente cuando el médico registra una cirugía
  - Si push no está disponible, el aviso queda dentro de la app
  - Dispara un aviso: `cirugia.registrada` (a la asistente) y todo pendiente asignado a una persona (a esa persona); nadie recibe push de lo que hizo él mismo
  - El aviso no lleva nombre del paciente, diagnóstico ni monto: solo qué pasó y la liga a la pantalla, porque se ve con el teléfono bloqueado
  - Las suscripciones se guardan por usuario y consultorio, con RLS; se borran al cerrar sesión, al desactivar al usuario y cuando el proveedor responde 404 o 410
  - El servidor solo envía a los proveedores de push conocidos (lista cerrada): la dirección la manda el navegador y no puede apuntar a la red interna
  - Una falla o demora del push no detiene ni deshace lo que se estaba guardando
  - Las llaves VAPID viven en el entorno; sin ellas la app funciona y el aviso queda dentro de la app. El runbook dice cómo crearlas
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Es una sola tarea porque manifest, service worker y suscripción push solo funcionan juntos
  - Recipe: flow · Hero: aviso de instalación
- **Tests:** suscripcion_push_se_guarda_por_usuario, aviso_se_envia_al_usuario_correcto, sin_push_el_aviso_queda_en_la_app, el_aviso_no_lleva_datos_del_paciente, direccion_desconocida_se_rechaza, suscripcion_vencida_se_borra
- **Verify:** `uv run pytest -q app/tests/test_push.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la tabla `suscripciones_push` con RLS y su migración

## QRX-028 · Página pública de Quirox

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §0 · §1
- **Depends on:** QRX-008, QRX-043
- **Paths:** web/src/features/landing/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Hecha con el skill `landing-story`: la idea en 5 segundos, un dato con fuente de §10, pantallas reales y el llamado a la acción
  - Capturas a 1280×720 y 390×844
  - Recipe: landing · Hero: frase principal con captura del calendario
- **Test-First:** no (página de contenido; la verifican design-lint y las capturas)
- **Verify:** `npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** correr el skill `landing-story` con `IDEA.md`

## QRX-029 · Facturas: subir CFDI y cotejar contra el cargo

- **Type:** feature
- **Priority:** P1
- **Estimate:** 6 h
- **Rubric / Spec:** IDEA.md §5 CFDI · §6 Factura
- **Depends on:** QRX-001, QRX-022
- **Paths:** app/routers/facturas.py, app/services/facturas.py, app/tests/test_facturas.py, web/src/features/facturas/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Se suben XML y PDF; el XML se lee con un parser determinista (UUID, total, RFC, forma de pago, uso CFDI) según el Anexo 20
  - Se compara contra el cargo y se marca cualquier diferencia
  - Recipe: detail · Hero: cotejo de factura
- **Tests:** lee_uuid_y_total_del_xml, marca_diferencia_entre_factura_y_cargo, rechaza_xml_mal_formado
- **Verify:** `uv run pytest -q app/tests/test_facturas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el parser del XML con un CFDI ficticio

## QRX-030 · Verificación en dos pasos (2FA)

- **Type:** feature
- **Priority:** P1
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §6 Usuario · `docs/specs/001-acceso/`
- **Depends on:** QRX-001, QRX-009
- **Paths:** app/routers/dos_pasos.py, app/services/dos_pasos.py, app/tests/test_dos_pasos.py, web/src/features/dos-pasos/, app/models/acceso.py, app/services/auth.py, app/routers/auth.py, app/deps.py, app/config.py, migrations/versions/, pyproject.toml, uv.lock
- **Freeze-Allowed:** no
- **Acceptance:**
  - TOTP con app de autenticación y códigos de respaldo; obligatorio para el médico
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Recipe: flow · Hero: código QR de activación
- **Tests:** codigo_totp_valido_completa_el_login, codigo_invalido_no_completa_el_login, codigo_de_respaldo_solo_sirve_una_vez
- **Verify:** `uv run pytest -q app/tests/test_dos_pasos.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la verificación TOTP con un reloj falso

## QRX-031 · Notas internas y @menciones entre doctor y asistente

- **Type:** feature
- **Priority:** P2
- **Estimate:** 4 h
- **Rubric / Spec:** IDEA.md §6 NotaInterna
- **Depends on:** QRX-001, QRX-010, QRX-012
- **Paths:** app/routers/notas_internas.py, app/services/notas_internas.py, app/tests/test_notas_internas.py, web/src/features/notas-internas/
- **Freeze-Allowed:** no
- **Acceptance:**
  - Nota ligada a un paciente, cita o trámite; una @mención crea un pendiente para esa persona y le llega en vivo
  - Recipe: list · Hero: hilo de notas
- **Tests:** mencion_crea_pendiente_para_el_mencionado, nota_queda_ligada_a_su_registro
- **Verify:** `uv run pytest -q app/tests/test_notas_internas.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir el detector de @menciones

## QRX-032 · Acceso: invitaciones y administración de usuarios

- **Type:** feature
- **Priority:** P0
- **Estimate:** 6 h
- **Rubric / Spec:** `docs/specs/001-acceso/`
- **Depends on:** QRX-001, QRX-002, QRX-007, QRX-009, QRX-008
- **Uses contract:** QRX-008
- **Paths:** app/routers/usuarios.py, app/routers/invitaciones.py, app/services/usuarios.py, app/services/invitaciones.py, app/tests/test_usuarios.py, web/src/features/invitacion/, web/src/App.tsx
- **Freeze-Allowed:** no
- **Acceptance:**
  - Invitaciones de un solo uso con vencimiento; solo el médico invita (criterios I1 a I8 de la spec 001)
  - Desactivar usuarios y cambiar su rol, sin dejar al consultorio sin médico activo (criterio R6)
  - Pantalla para aceptar la invitación
  - Usa las dependencias, permisos y funciones de base que entrega QRX-009
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Recipe: flow · Hero: aceptar invitación
- **Tests:** desactivar_usuario_cierra_sus_sesiones, no_se_puede_quitar_el_ultimo_medico, medico_invita_usuario, asistente_no_puede_invitar, aceptar_invitacion_crea_usuario_en_el_consultorio, invitacion_vencida_o_usada_se_rechaza, invitacion_no_mueve_usuarios_entre_consultorios, usuario_desactivado_no_entra_y_conserva_registros, desactivar_revoca_sus_invitaciones, invitacion_solo_se_usa_una_vez, invitar_no_revela_correos_de_otro_consultorio
- **Verify:** `uv run pytest -q app/tests/test_usuarios.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `medico_invita_usuario` contra las dependencias de QRX-009

## QRX-033 · El service worker no debe responder las rutas de /api

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Rubric / Spec:** revisión posterior al merge de QRX-001 (b5afa64)
- **Depends on:** QRX-001
- **Paths:** web/vite.config.ts, app/tests/test_pwa.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - Con el service worker activo, abrir `/api/health` (o un PDF o archivo bajo `/api`) devuelve la respuesta del servidor y no el HTML de la aplicación
  - `workbox.navigateFallbackDenylist` excluye `/api/`
- **Tests:** el_service_worker_no_intercepta_api
- **Verify:** `uv run pytest -q app/tests/test_pwa.py && npm --prefix web run build`
- **Next step:** escribir el test y verlo fallar

## QRX-034 · Comandos del operador: primer médico y contraseñas olvidadas

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** `docs/specs/001-acceso/` (plan §Design, «Alta inicial»; spec, pregunta abierta sobre contraseñas olvidadas) · ADR 0003
- **Depends on:** QRX-001, QRX-007, QRX-009
- **Paths:** app/operador.py, app/tests/test_operador.py, app/fixtures/__main__.py, docs/operador.md
- **Reads:** app/services/auth.py, app/db.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - `uv run python -m app.operador alta` crea un consultorio y su primer médico; lo escribe la cuenta dueña y funciona aunque no sea superusuario
  - `uv run python -m app.operador contrasena` restablece la de un usuario y cierra todas sus sesiones, con la cuenta de la aplicación
  - La contraseña se pide dos veces en la terminal, nunca por argumento, y cumple el mínimo de la spec
  - Si el correo o el slug ya existen, o el usuario no existe, terminan con un mensaje claro y sin cambiar nada
  - `python -m app.fixtures` escribe con la cuenta dueña aunque exista `APP_DATABASE_URL`
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - `docs/operador.md` explica los dos comandos paso a paso
  - Fuera de alcance: recuperación por correo
- **Tests:** alta_crea_consultorio_y_medico_que_puede_entrar, alta_con_correo_o_slug_repetido_no_cambia_nada, alta_rechaza_contrasena_corta, alta_funciona_con_dueno_sin_superusuario, restablecer_contrasena_cierra_todas_las_sesiones, restablecer_de_un_correo_inexistente_no_cambia_nada, semilla_usa_la_cuenta_duena
- **Verify:** `uv run pytest -q app/tests/test_operador.py`
- **Next step:** escribir `alta_funciona_con_dueno_sin_superusuario`: RLS está forzado y el dueño tampoco inserta sin fijar antes el id del consultorio

## QRX-035 · Login resistente a ráfagas y a fallas de limpieza

- **Type:** feature
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** `docs/specs/001-acceso/` · hallazgos MEDIUM y LOW de la revisión de seguridad de QRX-009
- **Depends on:** QRX-001, QRX-007, QRX-009
- **Paths:** app/services/auth.py, app/config.py, app/models/acceso.py, migrations/versions/20261225_0003_limpiar_intentos.py, migrations/versions/20261226_0004_indice_intentos.py, app/tests/test_login_resistente.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - Hay un tope configurable de contraseñas que se verifican a la vez; las demás esperan su turno, para que una ráfaga de logins no agote la memoria
  - Si la limpieza de `intentos_login` falla, el login correcto termina bien y el error queda en el log
  - La limpieza usa un índice por fecha; `alembic check` no detecta diferencias
  - Dos logins correctos simultáneos entran los dos aunque haya que renovar el hash
  - Las migraciones suben y bajan también cuando quien migra es el propio rol `quirox_owner`; se corrige en la 0003 porque todavía no hay ninguna base desplegada
  - Es una sola tarea porque todo cambia el mismo flujo de login y su tabla de intentos
  - Revisión de `security-reviewer` sin hallazgos HIGH
- **Tests:** verificaciones_simultaneas_respetan_el_tope, fallo_de_limpieza_no_impide_el_login, limpieza_usa_el_indice_por_fecha, logins_simultaneos_con_rehash_entran_los_dos, migraciones_suben_y_bajan_como_quirox_owner
- **Verify:** `uv run pytest -q app/tests/test_login_resistente.py app/tests/test_auth.py && uv run alembic check`
- **Next step:** escribir `fallo_de_limpieza_no_impide_el_login` haciendo fallar `limpiar_intentos_login()`

## QRX-036 · Configuración de despliegue segura detrás del proxy

- **Type:** chore
- **Priority:** P0
- **Estimate:** 2 h
- **Rubric / Spec:** ADR 0003 · hallazgo MEDIUM de la revisión de seguridad de QRX-009
- **Depends on:** QRX-001, QRX-009, QRX-034
- **Paths:** Dockerfile, render.yaml, app/tests/test_despliegue.py, docs/runbook.md, docs/contracts/api.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - uvicorn arranca con `--no-proxy-headers`: comprobado con el servidor real, inventar `X-Forwarded-For` no evita el límite por IP
  - `render.yaml` pide `APP_DATABASE_URL`, `ORIGEN_APP` y `SALTOS_PROXY`
  - El runbook enlaza `docs/operador.md`, ya no pide apuntar `APP_DATABASE_URL` al dueño para la semilla y dice cómo comprobar el número de proxies en el primer despliegue
  - `docs/contracts/api.md` ya no lista como pendientes las funciones que entregó QRX-009
  - Fuera de alcance: desplegar, contratar servicios y elegir región; lo decide una persona
- **Tests:** el_servidor_ignora_cabeceras_de_proxy_inventadas, render_pide_las_variables_de_acceso
- **Verify:** `uv run pytest -q app/tests/test_despliegue.py`
- **Next step:** escribir `el_servidor_ignora_cabeceras_de_proxy_inventadas` arrancando uvicorn con el mismo comando del `Dockerfile`

## QRX-037 · Cerrar los hallazgos de seguridad antes de desplegar

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** `docs/specs/001-acceso/` · ADR 0003 · hallazgos MEDIUM y LOW de las revisiones de QRX-034, QRX-035 y QRX-036
- **Depends on:** QRX-034, QRX-035, QRX-036
- **Paths:** app/operador.py, app/fixtures/__main__.py, app/services/auth.py, app/config.py, app/tests/test_hallazgos_despliegue.py, docs/runbook.md, docs/operador.md, docs/contracts/api.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - `python -m app.fixtures` muestra servidor y base (sin contraseña) y pide escribir el nombre de la base para continuar; sin terminal exige `--base NOMBRE`, y si no coincide no escribe nada
  - La prueba `semilla_usa_la_cuenta_duena` (QRX-034) se adapta a la confirmación; requiere que una persona lo autorice antes de editarla
  - Una fila bloqueada en `intentos_login` no retrasa el login más de 1 s; la limpieza se abandona y queda en el log
  - Si alguien pasa la contraseña como argumento a `app.operador`, el error no la repite
  - Ctrl+C mientras se guarda ya no afirma «no se cambió nada»: pide comprobar el resultado
  - Una URL de base mal escrita no muestra ninguna parte de su contraseña
  - `contrasena` muestra el nombre de la cuenta sin caracteres de control
  - `CONTRASENAS_SIMULTANEAS` tiene un máximo de 16
  - Runbook, «Comprobar `SALTOS_PROXY`»: antes de poner un CDN se comprueba cada dirección pública y se cierra la de `onrender.com`; se empieza en 1 y se sube de uno en uno; la consulta filtra el intento de la prueba y se explica qué hacer con un 429
  - Runbook, despliegue: la consulta de privilegios va antes de los pasos y dice qué resultado se espera
  - `docs/contracts/api.md` aclara que `auth_consultorio_por_slug` da NULL sin coincidencia y que `auth_usuario_por_correo` espera el correo normalizado e incluye cuentas inactivas
  - Son una sola tarea porque son correcciones cortas del mismo flujo de acceso y su guía
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Fuera de alcance: permisos tras bajar la migración 0003 con otra cuenta y conexiones ocupadas mientras se espera turno (anteriores, solo en ráfagas o desarrollo)
- **Tests:** semilla_no_escribe_sin_confirmar_la_base, login_no_espera_a_una_limpieza_bloqueada, contrasena_por_argumento_no_se_repite_en_el_error, interrumpir_al_guardar_no_afirma_que_nada_cambio, url_mal_escrita_no_muestra_la_contrasena
- **Verify:** `uv run pytest -q app/tests/test_hallazgos_despliegue.py app/tests/test_operador.py app/tests/test_auth.py`
- **Next step:** escribir `login_no_espera_a_una_limpieza_bloqueada` con otra conexión que retenga una fila vieja

## QRX-038 · Las cirugías registradas aparecen en la agenda

- **Type:** feature
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** IDEA.md §4 paso 4 («aparece en el calendario») · criterio que QRX-018 dejó pendiente
- **Depends on:** QRX-014, QRX-018
- **Paths:** web/src/features/calendario/, app/routers/cirugias.py, app/services/cirugias.py, app/tests/test_cirugias_agenda.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - La agenda muestra las cirugías del médico elegido en la semana que se está viendo, con hora, paciente, procedimiento y hospital, y distingue las urgencias
  - Una cirugía de madrugada, de noche, en sábado o en domingo también se ve, aunque la cuadrícula solo dibuje de lunes a viernes de 8:00 a 17:00
  - Se ven con cualquier sede elegida: una cirugía tiene hospital, no sede
  - No se arrastran ni bloquean huecos: no guardan duración, así que la asistente las ve y decide
  - Una cirugía registrada en otro dispositivo aparece sin recargar (`cirugia.registrada`)
  - Si fallan las cirugías, las citas se siguen viendo y se avisa
  - `GET /api/cirugias` acepta `medico_id` opcional
  - Recipe: calendar · Hero: calendario
- **Tests:** cirugias_se_filtran_por_medico, medico_de_otro_consultorio_no_devuelve_cirugias
- **Verify:** `uv run pytest -q app/tests/test_cirugias_agenda.py app/tests/test_cirugias.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `cirugias_se_filtran_por_medico` con dos médicos del mismo consultorio

## QRX-039 · El menú cabe en celular y escritorio, con «Más»

- **Type:** bug
- **Priority:** P0
- **Estimate:** 4 h
- **Rubric / Spec:** `web/DESIGN.md` §Shell («6 entradas como máximo y el resto en un menú») · IDEA.md §5 (celular primero)
- **Depends on:** QRX-008, QRX-032
- **Paths:** web/src/App.tsx, web/src/lib/ui/, web/DESIGN.md
- **Freeze-Allowed:** no
- **Test-First:** no (es navegación visual y `web/` no tiene corredor de pruebas; se comprueba en navegador real con las medidas de abajo)
- **Acceptance:**
  - Escritorio: Agenda, Solicitudes, Pendientes, Pacientes, Consulta y Cirugías; el resto (hoy Documentos, Equipo y Seguridad) en «Más»
  - Celular: Agenda, Pacientes, Consulta, Cirugías y «Más», que abre las demás
  - «Formulario» y «Liga» no salen en el menú: son páginas del paciente; sus ligas siguen abriendo igual, sin la barra
  - Una función nueva cae sola en «Más», así que agregar pantallas no vuelve a romper el menú
  - Si la vista abierta está en «Más», el botón se marca como activo
  - «Más» se abre y se cierra con teclado (Enter, Escape, foco visible) y al tocar fuera; controles de 44 px o más
  - A 360, 390, 768, 1024 y 1280 px la página no se desborda a lo ancho y ninguna etiqueta se encima ni se corta
  - `web/DESIGN.md` §Shell describe qué va en la barra y qué en «Más»
  - Recipe: shell (no es una pantalla) · Hero: la barra de navegación
  - Fuera de alcance: el cambio a tema claro
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** medir el desborde actual a las cinco anchuras y dejar la lista de vistas principales en `App.tsx`

## QRX-040 · Tema claro en toda la app

- **Type:** feature
- **Priority:** P0
- **Estimate:** 5 h
- **Rubric / Spec:** IDEA.md §0 («tema claro», requisito fijo del cliente) · quita la excepción oscura de `web/DESIGN.md`
- **Depends on:** QRX-008, QRX-039
- **Paths:** web/src/index.css, web/DESIGN.md, web/src/lib/ui/, web/public/design-lock/screens/
- **Freeze-Allowed:** no
- **Test-First:** no (son tokens de color; se comprueba con el contraste medido y capturas en navegador real)
- **Acceptance:**
  - Se conserva la dirección «Ficha» (formas, tipografía, espacios y recetas); solo cambian los colores
  - Antes de aplicarlo se muestran dos paletas claras con capturas de Agenda, Consulta y Pacientes a 390 y 1280, y una persona elige; la elección se registra con `uak decision`
  - Toda la app es clara, también controles nativos (listas, fechas, barras de desplazamiento) y las páginas que abre el paciente; no hay selector de tema
  - Contraste medido en el navegador: 4.5:1 o más en texto, incluidos el secundario, los mensajes de error y las etiquetas de estado; 3:1 o más en bordes de campos y foco
  - Los estados (bien, aviso, mal) se distinguen entre sí y del color de acento sin depender solo del color
  - Ningún color suelto en las pantallas: todo sale de los tokens de `index.css`
  - `web/DESIGN.md` lleva la paleta nueva y sin la excepción; se renuevan las seis capturas bloqueadas
  - Recipe: sistema de diseño (no es una pantalla) · Hero: los tokens de color
  - Son una sola tarea porque tokens, guía y capturas deben cambiar juntos
  - Fuera de alcance: modo oscuro opcional, cambios de composición y los colores del ícono de la PWA (QRX-027)
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** armar las dos paletas claras y sus capturas para que una persona elija

## QRX-041 · Caja: fondo a medianoche, avisos exactos y botón principal

- **Type:** bug
- **Priority:** P0
- **Estimate:** 2 h
- **Rubric / Spec:** `docs/specs/003-cobros/` §K (K1, K5) · hallazgos menores de la revisión de QRX-023 (PR 42)
- **Depends on:** QRX-022, QRX-023
- **Paths:** web/src/features/caja/, web/src/features/cobros/datos.ts, app/routers/caja.py, app/services/caja.py, app/tests/test_caja.py, docs/specs/003-cobros/plan.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - El formulario de apertura muestra el día al que irá el fondo; si la pantalla pasa a otro día, el monto escrito se borra y no se envía solo con la fecha nueva
  - `POST /api/caja/apertura` exige `fecha`: sin ella responde 422 y no guarda nada
  - Si cambió el día, el aviso no afirma que el fondo no se guardó, porque pudo guardarse justo antes de perder la respuesta: pide revisar la caja del día anterior
  - Mientras la caja de hoy no tiene fondo, el botón principal es «Abrir caja» y «Cerrar corte» queda como secundario; en días pasados o con la caja ya abierta, el principal es «Cerrar corte»
  - Cobrar o revertir en un día cerrado avisa en Cobros que el movimiento no se registró y que hay que capturarlo de nuevo mañana
  - Las pruebas de carrera deciden quién gana: un reverso y una apertura que llegan antes del cierre quedan en el acta; si llegan después, responden 409 y el acta no cambia
  - La prueba de medianoche simula el cambio de día del servidor entre leer la caja y registrar el fondo
  - `plan.md` incluye `fecha` en la apertura, `version` en el cierre y los errores `cambio_el_dia` y `corte_cambio`
  - Son una sola tarea porque son correcciones cortas del mismo flujo de caja
  - Recipe: detail · Hero: corte del día
  - Se comprueba en navegador real a 390 y 1280, con el cambio de día simulado
  - Fuera de alcance: gastos y retiros, límite de antigüedad para cerrar días pasados y hacer obligatoria `version` (la web siempre la manda)
- **Tests:** apertura_exige_el_dia_que_se_vio, fondo_visto_ayer_no_se_guarda_hoy, reverso_antes_del_cierre_queda_en_el_acta, reverso_despues_del_cierre_no_entra, apertura_antes_del_cierre_queda_en_el_acta
- **Verify:** `uv run pytest -q app/tests/test_caja.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir `apertura_exige_el_dia_que_se_vio` y verla fallar

## QRX-042 · Caja y Cobros: avisos tras perder la respuesta y un solo botón principal

- **Type:** bug
- **Priority:** P0
- **Estimate:** 1 h
- **Rubric / Spec:** `docs/specs/003-cobros/` §K · hallazgos menores de la revisión de QRX-041 (PR 44)
- **Depends on:** QRX-041
- **Paths:** web/src/features/caja/, web/src/features/cobros/datos.ts, docs/specs/003-cobros/plan.md
- **Freeze-Allowed:** no
- **Test-First:** no (son avisos y botones, y `web/` no tiene corredor de pruebas; se comprueba en navegador real)
- **Acceptance:**
  - En Cobros, un día cerrado avisa que este intento no se registró y pide revisar la cuenta antes de capturarlo mañana: un intento anterior sin respuesta pudo guardarse
  - Se comprueba el caso completo: el pago se guarda, se pierde la respuesta, se cancela, se cierra la caja y se captura otra vez; hay un solo pago y el aviso no pide repetirlo sin revisar
  - Mientras se confirma el cierre no se ve «Abrir caja»; al volver a contar, reaparece con el monto que se había escrito
  - El aviso «Cambió el día» dice que se borró lo escrito y desaparece al abrir la caja nueva o cerrar su corte
  - `plan.md` incluye el 503 `ocupado` y el 422 `fecha_futura` de la caja
  - Recipe: detail · Hero: corte del día
  - Se comprueba en navegador real a 390 y 1280
  - Fuera de alcance: cambios en el servidor
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** reproducir en el navegador el pago con respuesta perdida seguido del cierre

## QRX-043 · Pantalla para iniciar y cerrar sesión

- **Type:** feature
- **Priority:** P0
- **Estimate:** 3 h
- **Rubric / Spec:** `docs/specs/001-acceso/` · IDEA.md §2 (el servidor ya autentica desde QRX-009; la web nunca tuvo dónde entrar)
- **Depends on:** QRX-009, QRX-030, QRX-032, QRX-039
- **Paths:** web/src/features/login/, web/src/features/dos-pasos/, web/src/App.tsx, web/src/lib/sesion.ts, web/src/lib/ui/AppShell.tsx, web/src/lib/ui/NavBar.tsx, web/DESIGN.md
- **Freeze-Allowed:** no
- **Test-First:** no (las reglas viven en el servidor y ya tienen pruebas; `web/` no tiene corredor de pruebas y esto se comprueba en navegador real)
- **Acceptance:**
  - Sin sesión, la app muestra solo la pantalla de entrada; las ligas públicas (invitación, documentos del paciente y formulario web) siguen abriendo sin ella
  - Se entra con correo y contraseña y, si la cuenta tiene segundo paso, con el código de la app o uno de respaldo; al terminar se abre la pantalla que se quería ver
  - El médico que todavía no activa el segundo paso, cuando es obligatorio, llega directo a activarlo y no a una app llena de errores
  - Los mensajes no revelan si un correo existe; con demasiados intentos dicen cuánto esperar; sin red lo dicen en español
  - Si la sesión termina a media captura, se pide entrar encima de lo que se estaba escribiendo y no se pierde el texto; si entra otra persona, no ve nada de la anterior
  - Se puede cerrar sesión desde el menú en celular y computadora, y las demás pestañas quedan fuera
  - Funciona con el gestor de contraseñas del aparato; la contraseña y los códigos no quedan en la liga, en el almacenamiento del navegador ni en la consola
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Recipe: flow · Hero: formulario de entrada
  - Se comprueba en navegador real a 390 y 1280
  - Fuera de alcance: recuperar la contraseña por correo (hoy la cambia el operador, runbook) y cambiarla desde la app
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** crear `web/src/lib/sesion.ts` con el estado de la sesión y reproducir en el navegador la app sin sesión

## QRX-044 · Segundo paso con una señal fija y avisos que respetan «Apagar»

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Rubric / Spec:** `docs/specs/001-acceso/` T1 · IDEA.md §7 (push) · hallazgos bajos de las revisiones de los PR 50 y 52
- **Depends on:** QRX-027, QRX-043
- **Paths:** app/routers/auth.py, app/tests/test_dos_pasos.py, web/src/lib/sesion.ts, app/services/push.py, app/tests/test_push.py, web/src/features/avisos/, docs/contracts/api.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - `GET /api/auth/yo` dice con un campo propio si a la persona le falta activar el segundo paso; la web usa ese campo y ya no busca «dos pasos» en el texto de un error ni hace una petición de más
  - Si reactivar los avisos falla al entrar y la persona los apaga antes del reintento, se quedan apagados
  - Las suscripciones de sesiones que terminaron su vida máxima se borran; las de sesiones vencidas solo por inactividad se conservan
  - En Android, si el navegador no ofrece instalar, «Activar avisos» es el botón principal
  - Un consultorio con muchos avisos en espera no deja sin avisos a los demás
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Recipe: flow · Hero: aviso de instalación
  - Se comprueba en navegador real a 390 y 1280
- **Tests:** yo_dice_si_falta_el_segundo_paso, yo_no_pide_segundo_paso_a_la_asistente, suscripcion_de_sesion_terminada_se_borra, un_consultorio_lleno_no_quita_avisos_a_otro
- **Verify:** `uv run pytest -q app/tests/test_dos_pasos.py app/tests/test_push.py && npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la prueba de `/api/auth/yo` para un médico sin segundo paso y verla fallar

## QRX-045 · La nota no se pierde al salir ni se envía con la sesión de otra persona

- **Type:** bug
- **Priority:** P1
- **Estimate:** 3 h
- **Rubric / Spec:** `docs/specs/001-acceso/` · hallazgos bajos de la revisión del PR 50
- **Depends on:** QRX-017, QRX-043, QRX-044
- **Paths:** web/src/lib/sesion.ts, web/src/features/login/, web/src/features/consulta/Editor.tsx, web/src/features/dictado/Dictado.tsx, web/src/App.tsx
- **Freeze-Allowed:** no
- **Test-First:** no (todo ocurre en el navegador y `web/` no tiene corredor de pruebas; se comprueba en navegador real contra el servidor)
- **Acceptance:**
  - «Cerrar sesión» guarda primero lo que falta de la nota; si no se puede guardar, lo dice y deja elegir entre quedarse o salir sin guardar
  - Con otra pestaña que tiene texto sin guardar, tampoco se pierde sin aviso
  - Si la sesión vence y entra otra persona, no sale ninguna petición con la nota de la anterior; se avisa que quedó texto sin guardar, sin enseñarlo ni decir de qué paciente es
  - Si vuelve a entrar la misma persona, su texto sigue ahí y se guarda una sola vez
  - Si la sesión vence mientras se dicta, la grabación se detiene y el micrófono se apaga
  - Recipe: flow · Hero: formulario de entrada
  - Se comprueba en navegador real a 390 y 1280, mirando las peticiones que salen
  - Fuera de alcance: guardar borradores en el aparato
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** reproducir en el navegador la salida con texto sin guardar y el cambio de persona

## QRX-046 · Facturas: el lint de la búsqueda no puede romper el smoke

- **Type:** bug
- **Priority:** P1
- **Estimate:** 1 h
- **Rubric / Spec:** `docs/specs/003-cobros/` · seguimiento de QRX-029 (su revisión no corrió `npm run lint`)
- **Depends on:** QRX-029
- **Paths:** web/src/features/facturas/index.tsx
- **Freeze-Allowed:** no
- **Test-First:** no (`web/` no tiene corredor de pruebas; se comprueba en navegador real y con el lint)
- **Acceptance:**
  - `npm --prefix web run lint` pasa sin errores: `setBuscando(true)` y `setError('')` ya no se llaman de forma síncrona dentro del efecto de búsqueda (`react-hooks/set-state-in-effect`, línea 50)
  - El comportamiento no cambia: al escribir se muestra «Buscando…», el error anterior se limpia al empezar otra búsqueda y no tapa «Sin resultados»
  - `bash .uak/bin/smoke` completo vuelve a pasar en `main`
  - Recipe: detail · Hero: cotejo de factura (sin cambios visuales)
  - Se comprueba en navegador real a 390 y 1280 con la búsqueda lenta y con la búsqueda que falla
  - Fuera de alcance: cualquier otro cambio de la pantalla de facturas
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** mover `setBuscando(true)` y `setError('')` al manejador que cambia el texto, o derivarlos del estado de la petición

## QRX-047 · Tiempo real exige el segundo paso y los avisos no se traban entre sí

- **Type:** bug
- **Priority:** P1
- **Estimate:** 2 h
- **Rubric / Spec:** `docs/specs/001-acceso/` T1 · hallazgos bajos de la revisión del PR 56
- **Depends on:** QRX-027, QRX-044
- **Paths:** app/routers/tiempo_real.py, app/services/tiempo_real.py, app/tests/test_tiempo_real.py, app/services/push.py, app/tests/test_push.py, docs/contracts/api.md
- **Freeze-Allowed:** no
- **Acceptance:**
  - Con el segundo paso obligatorio, `/api/ws` no abre la conexión de un médico que no lo ha activado, igual que el resto de la API; al activarlo, conecta sin volver a entrar
  - La asistente, y el médico que ya lo activó, se conectan como hoy
  - Dos personas del mismo consultorio con sesiones terminadas activan sus avisos al mismo tiempo y las dos quedan activas: hoy una puede fallar por un interbloqueo en la base
  - Revisión de `security-reviewer` sin hallazgos HIGH
- **Tests:** ws_rechaza_al_medico_sin_segundo_paso, ws_acepta_al_medico_con_segundo_paso, ws_no_pide_segundo_paso_a_la_asistente, dos_altas_a_la_vez_no_se_traban
- **Verify:** `uv run pytest -q app/tests/test_tiempo_real.py app/tests/test_push.py`
- **Next step:** escribir `ws_rechaza_al_medico_sin_segundo_paso` y verla fallar

## QRX-048 · Avisos claros al cerrar sesión y al interrumpirse un dictado

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Rubric / Spec:** `docs/specs/001-acceso/` · hallazgos menores de la crítica de diseño del PR 57
- **Depends on:** QRX-045
- **Paths:** web/src/App.tsx, web/src/lib/sesion.ts, web/src/features/login/, web/src/features/consulta/Editor.tsx, web/src/features/dictado/Dictado.tsx
- **Freeze-Allowed:** no
- **Test-First:** no (todo ocurre en el navegador y `web/` no tiene corredor de pruebas; se comprueba en navegador real contra el servidor)
- **Acceptance:**
  - Con el aviso de texto sin guardar a la vista hay un solo botón principal en la pantalla, y la nota dice «Sin guardar», no «Guardando…»
  - El aviso dice qué pasó una sola vez y, si el texto está en otra pestaña, dice que hay que ir a ella
  - Si la sesión vence mientras se dicta, al volver la misma persona se le dice que la grabación se detuvo; si entra otra, se avisa que quedó algo sin guardar, sin decir de quién ni de qué paciente
  - Si no se puede cerrar la sesión desde la pantalla vencida o desde la de activar el segundo paso, el motivo aparece junto al botón que se tocó
  - Al quitar un aviso el foco no se pierde, y los avisos se anuncian con lector de pantalla
  - Recipe: flow · Hero: aviso de texto sin guardar
  - Se comprueba en navegador real a 390 y 1280, con captura de cada aviso en los dos anchos
  - Fuera de alcance: avisar de una adenda o una receta a medio escribir
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** capturar cada aviso como está hoy

## QRX-049 · Desactivar a una persona no se traba con quien activa avisos en su aparato

- **Type:** bug
- **Priority:** P2
- **Estimate:** 1 h
- **Rubric / Spec:** `docs/specs/001-acceso/` S4, R6 · hallazgo bajo de la revisión del PR 66
- **Depends on:** QRX-032, QRX-047
- **Paths:** app/services/usuarios.py, app/tests/test_usuarios.py
- **Freeze-Allowed:** no
- **Acceptance:**
  - Un médico desactiva a una persona justo cuando otro médico liga sus avisos en el aparato de ella: las dos operaciones terminan bien, sin interbloqueo en la base
  - Al terminar, la persona queda desactivada, sin sesiones y sin avisos en ese aparato
  - Lo mismo al cambiarle el rol a alguien
  - Dos médicos que se desactivan entre sí a la vez siguen turnándose y el consultorio nunca se queda sin médico
  - Revisión de `security-reviewer` sin hallazgos HIGH
  - Fuera de alcance: el tope de aparatos por persona y juntar en una sola función la regla del segundo paso
- **Tests:** desactivar_no_se_traba_con_un_alta_de_avisos, cambiar_rol_no_se_traba_con_un_alta_de_avisos
- **Verify:** `uv run pytest -q app/tests/test_usuarios.py app/tests/test_push.py`
- **Next step:** escribir `desactivar_no_se_traba_con_un_alta_de_avisos` y verla fallar

## QRX-050 · Detalles de las cirugías en la agenda

- **Type:** bug
- **Priority:** P2
- **Estimate:** 2 h
- **Rubric / Spec:** detalles menores de la revisión del PR 70 (QRX-038)
- **Depends on:** QRX-038
- **Paths:** web/src/features/calendario/
- **Freeze-Allowed:** no
- **Acceptance:**
  - A 390, con 7 y con 18 cirugías, el botón de cirugías lleva al título de la lista y se ven las primeras
  - Tras «Reintentar» con teclado, el foco queda en el aviso de cirugías o en la cuadrícula, no al principio de la página
  - Se entiende que el botón lleva a la lista antes de tocarlo
  - Una semana con urgencia se distingue de una sin urgencia en el botón, y una urgencia se distingue de una cirugía programada en la cuadrícula, sin depender solo del color
  - Queda claro que la lista incluye sábado y domingo aunque la cuadrícula termine en viernes
  - La cuadrícula no se mueve cuando terminan de cargar las cirugías, y una semana sin cirugías se distingue de una que aún carga
  - Con 4 cirugías la cuadrícula se sigue viendo al abrir, al menos 70 % a 390×844 y a 1280×720
  - Se comprueba en navegador real a 390 y 1280, con capturas en los dos anchos
  - Recipe: calendar · Hero: la cuadrícula de la semana
- **Test-First:** no (solo interfaz; el proyecto web no tiene pruebas unitarias y se comprueba en navegador)
- **Verify:** `npm --prefix web run lint && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** reproducir a 390 con 7 cirugías que el botón deja el título fuera de la vista
