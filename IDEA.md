# IDEA · Quirox

> **Tipo de proyecto: producto real con usuarios (modo marathon). No es un hackathon:** no hay evento, fecha límite, jurado ni rúbrica. Un cirujano piloto lo va a usar en su consultorio.
> Etiquetas: **[Decided]** · **[Recommended]** · **[To validate]**. Todo número que se cite sale de §10 con fuente.
> §4 → tareas verticales · §6 → contrato de datos · §7 → spikes técnicos · §8 → criterios de aceptación.
> Anexo con el detalle funcional completo (módulos, permisos, reglas): `Quirox_idea_v4.md` (pendiente de agregar al repo).

## 0. Nombre y marca
- Nombre: **Quirox** [Decided] · repo/dominio: `quirox` / <quirox.mx o quirox.app> [To validate] · tagline: **"Consultorio y quirófano, unidos en un solo lugar"** [Recommended].
- Look: <2–3 productos de referencia con liga o captura> · color de marca: <pendiente> [To validate]. Requisitos fijos del cliente [Decided]: tema claro, calendario como pantalla principal, animaciones sencillas (150–250 ms, respetando `prefers-reduced-motion`), responsive celular/tablet/computadora, PWA instalable.

## 1. En una línea
Para **el cirujano con práctica privada y su asistente**, que **pierden hasta el 75 % de su tiempo en tareas administrativas y tienen la información repartida entre la cabeza del doctor, el WhatsApp y la libreta de caja de la asistente y las fotos que manda el paciente** (§10), **Quirox** les permite **ver en una sola ficha, en tiempo real, cada paciente: cita, consulta, receta, cirugía, seguro, factura y pago, sin importar quién lo capturó**, a diferencia de **Doctoralia, que cobra por un directorio y agenda, pero deja fuera la caja, las aseguradoras, los documentos del paciente y lo que el doctor hace fuera del consultorio**.

Diferenciador frente a otro software médico: la mayoría es una agenda con chatbot o un expediente aislado. Quirox se diferencia en tres cosas: (1) **unificación doctor–asistente–paciente** en vivo (lo que hace uno aparece en la pantalla del otro); (2) **caso quirúrgico completo**, incluido el trámite con aseguradora (pago directo, programación, reembolso) y el registro de urgencias desde el celular; (3) **IA que convierte voz y documentos en datos** (dictado → nota, constancia fiscal o póliza → formulario), mientras que todos los montos los calcula código determinista.

## 2. Usuarios
| Persona | Momento | Necesidad | Paso del flujo |
|---|---|---|---|
| **Paciente** (llega por la web del doctor o Google) | Quiere cita; después tiene que entregar póliza y constancia fiscal | Pedir cita sin llamar y mandar documentos una sola vez | 1, 5 |
| **Ana, asistente** | En la computadora del consultorio, atiende WhatsApp, agenda y cobra | Convertir solicitudes en citas, saber qué falta cobrar o tramitar, que la caja cuadre | 2, 4, 5, 6 |
| **Dr. Jonathan, cirujano** | Entre consultorio, hospital y quirófano, casi siempre con el celular | Capturar consulta y receta rápido, avisar de una urgencia sin llamar a nadie | 3, 4 |

## 3. Caso de referencia (prueba de aceptación de punta a punta)
**Colecistectomía laparoscópica de una paciente asegurada en AXA, con pago directo.** En desarrollo y pruebas el paciente es ficticio (sin datos reales), pero el proceso de la aseguradora es público: AXA publica qué documentos pide para el pago directo (informe médico, solicitud de pago directo, estudios con interpretación). Por eso el resultado esperado del checklist se conoce de antemano y se puede verificar (§10).

Por qué este caso: recorre todo el flujo real del piloto en un solo paciente. Llega por la web, la asistente lo agenda, el doctor consulta y receta, el doctor registra la cirugía desde el celular, el paciente sube póliza y constancia fiscal, y al final la caja separa lo que paga la aseguradora del deducible que paga el paciente.

## 4. Flujo principal del MVP (cada paso = una tarea vertical)
Se usa a la vez desde **celular** (paciente/doctor) y **computadora** (asistente).

| # | El usuario hace | Ve en pantalla | API | Prio |
|---|---|---|---|---|
| 1 | El paciente llena el formulario en la web del doctor (nombre, teléfono, motivo, seguro AXA) y envía | En la pantalla de la asistente aparece al instante la tarjeta `SOL-000123` en la bandeja; en el celular se abre WhatsApp con el mensaje estructurado y el folio | `POST /api/solicitudes` (+ evento en tiempo real `solicitud.creada`) | P0 |
| 2 | La asistente arrastra la solicitud a un hueco del calendario | Se crean paciente y cita; el calendario no deja soltarla en un horario ocupado; la cita queda "por confirmar" | `POST /api/citas` | P0 |
| 3 | El doctor dicta en el celular ~20 s ("TA 120/80, FC 78… dolor en hipocondrio derecho… colecistitis crónica litiásica… plan: colecistectomía laparoscópica") y toca "Receta frecuente" | La nota se llena sola por secciones (signos vitales, observaciones, diagnóstico, plan) con IMC calculado; el doctor firma; se genera el PDF de la receta con sus datos y cédula; todo entra al historial | `POST /api/consultas/{id}/dictado` · `POST /api/consultas/{id}/firmar` · `POST /api/recetas` | P0 |
| 4 | Días después el doctor toca "+ Registrar cirugía/urgencia" en el celular | En la computadora de la asistente salta un aviso y se crean sus pendientes: pedir documentos de AXA, preparar el informe médico, registrar honorarios. La cirugía aparece en el calendario | `POST /api/eventos/cirugia` (+ evento `pendiente.creado`) | P0 |
| 5 | La asistente manda la liga de documentos; el paciente sube la foto de su póliza y su constancia de situación fiscal | Los archivos caen en el expediente como "por revisar"; la IA propone póliza, RFC, régimen y CP; el checklist de pago directo AXA marca qué falta; el informe médico sale prellenado desde el expediente | `POST /api/ligas/{token}/documentos` · `POST /api/documentos/{id}/extraer` · `GET /api/tramites/{id}/checklist` | P0 |
| 6 | La asistente registra el depósito de AXA y el pago del deducible por transferencia, y hace el corte | El cobro se ve con su detalle (consulta o cirugía de origen, qué se revisó, concepto, quién paga). Saldo en $0. El corte cuadra por forma de pago. Se descarga el historial clínico en PDF | `POST /api/pagos` · `GET /api/caja/corte?fecha=` · `GET /api/pacientes/{id}/historial.pdf` | P0 |

- Valor central en una frase: **lo que hace el paciente, el doctor o la asistente aparece al instante en la pantalla de los otros, y la IA convierte voz y documentos en datos listos para firmar.**
- Modo degradado (la app sigue sirviendo si falla algo externo):
  - Paso 1: si WhatsApp no abre, la solicitud igual queda en la bandeja de la asistente.
  - Paso 3: si la transcripción o el LLM fallan, el doctor captura la nota a mano en el mismo formulario; el audio queda guardado para reintentar.
  - Paso 5: si la extracción falla, la asistente llena los campos a mano viendo el documento.
  - Tiempo real: si el WebSocket se cae, la pantalla se refresca cada 2 s hasta reconectar.

## 5. Núcleo técnico
- Método:
  - **Libro de cargos y pagos** con partida doble simplificada: cada pago se aplica a líneas de cargo y el saldo es la suma de cargos menos los pagos aplicados. El corte de caja compara lo esperado por forma de pago con lo contado. Montos en enteros (centavos), nunca en flotantes.
  - **Agenda sin empalmes:** chequeo de traslape de intervalos `[inicio, fin)` por médico, con restricción de exclusión en PostgreSQL (`EXCLUDE USING gist`).
  - **Trámite de aseguradora como máquina de estados** (borrador → documentos pendientes → enviado → en revisión → autorizado/rechazado → pagado → cerrado), con temporizadores de alerta y reparto de montos: aseguradora paga `autorizado − deducible − coaseguro`, el paciente paga el resto.
  - **Tiempo real:** eventos de dominio (`solicitud.creada`, `cirugia.registrada`, `pago.registrado`) publicados por WebSocket a los usuarios del consultorio.
  - **IMC** = peso / talla². **CFDI:** el XML se lee con parser determinista según el Anexo 20 del SAT (UUID, total, RFC, forma de pago) y se compara contra el cargo.
- **El LLM no produce ningún número clave.** El LLM transcribe y acomoda el dictado en las secciones de la nota y extrae campos de imágenes o PDFs (póliza, constancia fiscal). Nunca calcula saldos, montos de aseguradora, cortes ni disponibilidad, nunca sugiere diagnósticos ni dosis, y todo lo que propone es un borrador que una persona acepta.
- Validación honesta [To validate]:
  - **Dictado → nota:** 30 dictados sintéticos escritos por el médico piloto con su nota de referencia. Métrica: exactitud por campo (signos vitales con coincidencia exacta; texto revisado por el médico) y **campos inventados = 0**.
  - **Constancia fiscal y póliza:** 20 documentos de prueba ficticios. Métrica: exactitud exacta por campo (RFC, CP, régimen, número de póliza).
  - **Montos:** pruebas unitarias del libro y del corte con casos de anticipos, parcialidades, pagos duplicados y reparto aseguradora/paciente.
  - Se reporta como "X de Y campos correctos", sin redondear a nuestro favor.

## 6. Datos (contrato en `app/schemas/`)
| Entidad | Campos clave | Fuente (licencia) |
|---|---|---|
| Consultorio, Usuario | id, nombre; usuario: rol (médico/asistente), cédula, institución del título, 2FA | Propio · datos semilla |
| Solicitud | folio `SOL-`, nombre, teléfono, motivo, tipo, aseguradora, estado, paciente_id | Formulario web · datos semilla |
| Paciente | nombre, nacimiento, teléfono, alergias[], antecedentes, pólizas[], perfiles_fiscales[] | Datos semilla (ficticios) |
| Cita | médico_id, sede_id, inicio, fin, tipo, estado | Datos semilla |
| Consulta (nota) | signos_vitales{ta,fc,fr,temp,spo2,peso,talla,imc}, observaciones, exploración, diagnósticos[], plan, firmada_en, adendas[] | Propio; estructura según NOM-004 (§10) |
| Receta | folio, consulta_id, medicamentos[{genérico, presentación, dosis, vía, frecuencia, duración}], estado | Propio; requisitos RIS arts. 29–30 (§10) |
| Caso / Cirugía | procedimiento, hospital, fecha, equipo[], estado, origen (programada/urgencia) | Datos semilla |
| TrámiteAseguradora | modalidad (pago directo/programación/reembolso), estado, folio, autorizado, deducible, coaseguro, historial[] | Checklist según documentos publicados de AXA (§10) |
| Documento / LigaDocumentos | tipo, dirección (enviado/recibido), estado (por revisar/confirmado), archivo, canal; liga: token, vencimiento | Datos semilla (imágenes ficticias) |
| PerfilFiscal / Factura | RFC, razón social, CP, régimen, uso CFDI, CSF + fecha; factura: UUID, XML, PDF, total, forma de pago | Catálogos públicos del SAT (§10) · datos semilla |
| Cargo / LíneaCargo / Pago | origen (consulta/cirugía), concepto, descripción interna, cantidad, precio_centavos, responsable; pago: forma, monto, referencia, comprobante | Datos semilla |
| Caja / Corte | fecha, fondo, movimientos[], esperado vs contado por forma, diferencia, cerrado_por | Propio |
| NotaInterna / Pendiente | autor, texto, @menciones, ligada_a; pendiente: asignado_a, origen, estado | Propio |
| Bitácora / SolicitudIA | quién, qué, cuándo; IA: función, sugerencia, resultado (aceptada/editada/descartada) | Propio |

## 7. IA y APIs externas (cada una = un spike técnico + modo degradado)
| Uso | Modelo/API [To validate] | Dueño de la llave | Si falla |
|---|---|---|---|
| Voz → texto (dictado) | API de transcripción en español (ej. Whisper o equivalente) | <...> | Captura manual; audio guardado para reintentar |
| Texto → nota estructurada (JSON validado contra el schema de Consulta) | LLM con salida estructurada (ej. Claude API) | <...> | Captura manual de la nota |
| Imagen/PDF → campos (póliza, constancia fiscal) | LLM con visión + parser de texto/QR de la CSF primero | <...> | Captura manual viendo el documento |
| WhatsApp desde la web | Liga `wa.me/<número>?text=` (sin API key) | — | La solicitud queda en la bandeja |
| Tiempo real | WebSocket propio (ej. Socket.IO) | — | Refresco cada 2 s |
| Correo y push | Proveedor de correo transaccional + Web Push | <...> | Avisos dentro de la app |
| PDF (receta, historial, informe) | Render HTML → PDF en servidor | — | Reintento en cola |

## 8. Criterios de éxito del piloto
| Criterio | Meta [To validate] | Cómo se comprueba |
|---|---|---|
| Flujo completo funciona | El caso de §3 corre de punta a punta en producción | Prueba E2E de los pasos 1–6 en CI |
| Menos tiempo administrativo | <meta a definir con el cliente> | Medición antes/después con la asistente piloto |
| Caja confiable | 0 diferencias no explicadas en el corte diario | Pruebas del libro + cortes reales del piloto |
| IA segura | 0 campos inventados; toda sugerencia aceptada por una persona | Validación de §5 + bitácora de IA |
| Uso en celular | El doctor registra consulta y cirugía desde el celular | PWA instalada en el teléfono del médico piloto |
| Privacidad | Aislamiento por consultorio y datos de salud protegidos | Revisión de seguridad antes del lanzamiento |

## 9. Alcance
- **Fuera de la primera versión:** pagos en línea / pasarela de pagos, directorio y reseñas, teleconsulta, app nativa, timbrado de CFDI (solo se suben los XML/PDF), recetas de controlados fracción I y II, firma electrónica, integración directa con aseguradoras u hospitales, WhatsApp Business API (fase 1.5).
- **Datos semilla para desarrollo y pruebas (ficticios):** pacientes, citas, notas, pólizas, constancias fiscales, facturas, respuestas y depósitos de la aseguradora, hospitales y equipo quirúrgico.
- **Idioma de la interfaz:** español (México).
- **Ética y datos:**
  - Ningún dato real de pacientes en desarrollo ni en pruebas.
  - Datos de salud tratados como sensibles según la LFPDPPP 2025: consentimiento y aviso de privacidad en el formulario web.
  - La IA no diagnostica ni sugiere medicamentos; toda sugerencia la revisa una persona y queda en la bitácora.
  - Las notas firmadas no se editan, solo se agregan adendas.
  - La receta se imprime para firma autógrafa.
  - Aislamiento por consultorio a nivel base de datos.

## 10. Datos citables (verificados el 2026-12-20)
| Dato | URL de la fuente |
|---|---|
| En Doctoralia, la gestión de tareas administrativas podía ocupar hasta el 75 % del tiempo del profesional | https://www.cio.com/article/4000136/doctoralia-optimiza-la-gestion-sanitaria-con-noa-su-asistente-impulsado-por-ia.html |
| Según Doctoralia, 90 % de los pacientes busca especialistas en línea y 84 % lee reseñas antes de elegir | https://dplnews.com/?p=318543 |
| El expediente clínico electrónico de Doctoralia es básico frente a una plataforma clínica completa (comparativa 2026) | https://www.medesk.net/es/blog/plataformas-para-consultas-medicas-online/ |
| Doctoralia ofrece recordatorios automáticos por email, SMS y WhatsApp | https://capterra.com/p/253301/Doctoralia-Pro/ |
| Hay médicos que rechazan los pagos online de Doctoralia porque la plataforma se queda un porcentaje | https://www.ocu.org/reclamar/empresas/doctoralia/c171c484f900cca285 |
| La NOM-004-SSA3-2012 (expediente clínico) está vigente desde el 13/12/2012 | https://platiica.economia.gob.mx/normalizacion/nom-004-ssa3-2012/ |
| La receta debe llevar nombre, domicilio, cédula, fecha y firma autógrafa, además de dosis, presentación, vía, frecuencia y duración (RIS arts. 29–30) | https://revistasinvestigacion.lasalle.mx/index.php/mclidi/article/download/611/675/1715 |
| La nueva LFPDPPP entró en vigor el 21-mar-2025 y considera sensibles los datos sobre el estado de salud | https://www.garrigues.com/es_ES/noticia/mexico-nueva-ley-federal-proteccion-datos-personales-posesion-particulares-introduce |
| AXA pide para el pago directo el informe médico, los estudios con interpretación y la solicitud de pago directo | https://axa.mx/documents/10928/22467808/GM-Guia-24.7contigo.pdf/ |
| GNP maneja pago directo, cirugía programada y reembolso | https://ahorraseguros.mx/seguros-de-gastos-medicos/guias/reembolso-gastos-medicos-gnp/ |
| El informe médico de BBVA Seguros tiene vigencia de 6 meses desde la firma | https://www.bbva.mx/content/dam/public-web/mexico/documents/personas/seguros/Informe_medico_Seguros_BBVA.pdf |
| Los honorarios médicos de persona física están exentos de IVA | https://praxiumconsultores.com/blog/cfdi-honorarios-medicos |
| Para deducir gastos médicos, el CFDI debe usar D01 e indicar la forma de pago | https://sat.gob.mx/minisitio/DeduccionesPersonales/gastos_medicos.html |
| Una liga `wa.me` puede abrir WhatsApp con un mensaje prellenado | https://help.klaviyo.com/hc/es-mx/articles/54553906644379 |
| ~90 % de los pacientes del médico piloto llegan por su página web [To validate: lo dijo el cliente, no hay fuente pública; no citarlo hasta medirlo] | — |
