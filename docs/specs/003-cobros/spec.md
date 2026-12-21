# Spec 003 · Cargos, pagos, caja y aseguradoras

- Status: draft · Owner: Cristopher · PROJECT principles: 1, 3, 4, 5, 6
- Fuente: `IDEA.md` §3, §4 (pasos 5 y 6), §5, §6, §9 y §10, y `.uak/TASKS.md` (QRX-021, 022, 023, 029). El anexo `Quirox_idea_v4.md` no está en el repo. Todo lo que no sale de esas fuentes está marcado **[propuesta, sin verificar]** y aparece en «Open questions».
- Compañeros: `plan.md` (diseño, datos, contratos y STRIDE) y ADR 0006 (libro de cargos). Acceso, roles y aislamiento son de la spec 001 (`docs/specs/001-acceso/`); aquí no se repiten.
- Todos los montos de este documento son **ficticios** y están en **centavos enteros** (`80000` = $800.00 MXN).

## Problem
Hoy la asistente lleva la caja en una libreta y los trámites de aseguradora en WhatsApp y en la memoria (`IDEA.md` §1). No hay forma de saber, por paciente, qué se cobró, quién lo paga (el paciente o la aseguradora), qué falta y quién recibió cada pago; y al final del día la caja no se puede cuadrar contra nada. El piloto pide «0 diferencias no explicadas en el corte diario» (`IDEA.md` §8) y que el caso de referencia termine con saldo en $0, separando lo que paga la aseguradora de lo que paga el paciente (`IDEA.md` §3 y §4 paso 6).

## Stories
- Como asistente, quiero registrar un cargo con sus líneas y quién paga cada una, para saber qué falta cobrar.
- Como asistente, quiero registrar un pago (anticipo, parcialidad o liquidación) y ver el saldo al instante, sin hacer cuentas.
- Como asistente, quiero que el mismo depósito no se registre dos veces, aunque yo lo capture dos veces o se repita la petición.
- Como asistente, quiero hacer el corte del día por forma de pago y ver la diferencia contra lo que conté.
- Como asistente, quiero llevar el trámite de la aseguradora por estados y saber cuánto paga la aseguradora y cuánto el paciente.
- Como médico, quiero ver quién cobró qué y cuándo, y que nadie pueda cambiar un monto ya registrado sin dejar rastro.

## Vocabulario
| Término | Significado |
|---|---|
| Cargo | Lo que se cobra por una consulta o una cirugía (su **origen**). Tiene una o más líneas. |
| Línea | Concepto, cantidad, `precio_centavos` y **responsable** (`paciente` o `aseguradora`). Importe = cantidad × precio. |
| Pago | Dinero recibido: **pagador** (`paciente` o `aseguradora`), forma de pago, monto, referencia, quién lo recibió. |
| Aplicación | Parte de un pago asignada a una línea. Un pago puede repartirse en varias líneas y una línea recibir varios pagos. |
| Reverso | Movimiento nuevo de signo contrario que anula uno anterior. Nada se edita ni se borra (ADR 0006). Un movimiento (línea, pago o aplicación) está **vigente** si no es un reverso ni ha sido revertido. Un movimiento revertido y su reverso suman 0 y quedan cerrados: no tienen saldo, no reciben aplicaciones y no se aplican a nada. |
| Saldo | Suma de importes de líneas − suma de aplicaciones. Siempre se calcula; nunca se guarda. El saldo **de una línea** solo existe para líneas vigentes (importe − aplicaciones); el de una línea revertida y el de su reverso es 0. |
| Saldo a favor | Parte de un pago **vigente** que todavía no está aplicada a ninguna línea (así se ve un **anticipo**). Un pago revertido y su reverso no dejan saldo a favor. |
| Parcialidad | Cada uno de varios pagos aplicados a la misma línea o cargo. |
| Corte | Cierre de caja de un día: esperado contra contado por forma de pago. |
| Trámite | Gestión con la aseguradora de un caso (pago directo, programación o reembolso). |

## Acceptance criteria (EARS)
Cada criterio termina con el nombre del test en que se convierte y la tarea que lo implementa. Los nombres con `*` ya están en `.uak/TASKS.md`; los demás los propone esta spec. Los casos `L`, `R`, `T` y `C` son las filas de «Casos numéricos». Los valores entre llaves están en «Parámetros».

### Libro: cargos y líneas
- B1. When un usuario con permiso crea un cargo, the system shall exigir paciente, origen (`consulta` o `cirugia`, con su id) y al menos una línea con concepto, cantidad entera ≥ 1, `precio_centavos` entero ≥ 0 y responsable. · `cargo_exige_origen_y_lineas` (QRX-022)
- B2. The system shall calcular el importe de una línea como `cantidad × precio_centavos` y el total del cargo como la suma de todas sus líneas (los reversos restan), con aritmética entera. · `saldo_es_cargos_menos_pagos_aplicados`* (QRX-022) · caso L3
- B3. If un monto llega como decimal, cadena, negativo, o mayor que {monto máximo}, the system shall responder 422 sin registrar nada. · `monto_no_entero_se_rechaza` (QRX-022)
- B4. The system shall calcular todo saldo en el momento de la consulta, sin leer ningún saldo guardado: el de un cargo, un paciente o un responsable como suma de importes de todas sus líneas (reversos incluidos, que restan) menos suma de todas sus aplicaciones; el de una línea vigente como su importe menos sus aplicaciones; el de una línea revertida o de un reverso es 0. · `saldo_es_cargos_menos_pagos_aplicados`* (QRX-022) · casos L1 a L3 y L13
- B5. While exista el libro, the system shall mantener el saldo de cada línea vigente entre 0 y su importe, y en 0 la suma de aplicaciones de toda línea revertida y de todo reverso. · `saldo_de_linea_nunca_es_negativo` (QRX-022) · casos L11 y L16
- B6. If alguien intenta modificar o borrar una línea, un pago o una aplicación ya registrados, the system shall rechazarlo; la única corrección es un reverso con motivo. · `libro_no_permite_editar_ni_borrar` (QRX-022)
- B7. When se revierte una línea que no tiene aplicaciones vigentes, the system shall agregar una línea de signo contrario ligada a la original, de modo que ambas sumen 0. · `reverso_de_linea_la_deja_en_cero` (QRX-022) · caso L13
- B8. If se intenta revertir una línea con aplicaciones vigentes, o un movimiento ya revertido, o un reverso, the system shall responder 409 sin cambios. · `no_se_revierte_dos_veces` (QRX-022)
- B9. The system shall mostrar cada cobro con su origen (consulta o cirugía), concepto, responsable, pagos aplicados y quién registró cada uno. · `detalle_de_cobro_muestra_origen_y_responsable` (QRX-022)
- B10. If una aplicación (explícita, automática, de anticipo o de reparto) tiene como destino una línea que no está vigente, the system shall no aplicarla; si es explícita responde 422 `linea_no_vigente` sin registrar nada. · `linea_revertida_no_recibe_pagos` (QRX-022) · casos L16, L17 y T3

### Pagos y aplicación
- P1. When se registra un pago, the system shall guardar pagador, forma, `monto_centavos` > 0, referencia, y tomar de la sesión quién lo recibió y del reloj del servidor cuándo y a qué día de caja pertenece; ignora esos tres datos si el cliente los envía. · `pago_registra_quien_cobro_desde_la_sesion` (QRX-022)
- P2. When el pago trae aplicaciones explícitas, the system shall aplicarlas tal cual; if alguna excede el saldo de su línea, apunta a una línea que no está vigente (B10), o la suma excede el monto del pago, the system shall responder 422 y no registrar el pago. · `aplicacion_no_excede_saldo_de_linea`, `linea_revertida_no_recibe_pagos` (QRX-022) · casos L11 y L17
- P3. When el pago no trae aplicaciones, the system shall aplicarlo solo a las líneas vigentes con saldo del mismo paciente cuyo responsable sea igual al pagador, de la más antigua a la más nueva, hasta agotar el pago; nunca a una línea revertida ni a un reverso. · `pago_sin_destino_se_aplica_a_la_linea_mas_antigua`, `linea_revertida_no_recibe_pagos` (QRX-022) · casos L4, L16 y T3
- P4. If el pagador del pago no coincide con el responsable de la línea, the system shall responder 422. · `deducible_lo_paga_el_paciente`* (QRX-022) · casos L12 y T4
- P5. If la forma de pago no es `efectivo` y no trae referencia, the system shall responder 422. **[propuesta]** · `pago_no_efectivo_exige_referencia` (QRX-022)
- P6. When se registra un pago, the system shall publicar `pago.registrado` solo a los usuarios del consultorio, con ids y sin montos ni nombres. · `pago_publica_evento_sin_datos_del_paciente` (QRX-022)
- P7. When se revierte un pago vigente, the system shall, en una sola transacción, revertir sus aplicaciones vigentes y agregar un pago de signo contrario con la misma forma, fechado en el día de caja actual; el pago original no cambia y, junto con su reverso, deja de tener saldo a favor. If el pago no está vigente, the system shall responder 409. · `reverso_de_pago_restaura_el_saldo`, `no_se_revierte_dos_veces` (QRX-022) · casos L10, L18 y C4
- P8. If se revierte un pago sin motivo, the system shall responder 422. · `reverso_exige_motivo` (QRX-022)

### Anticipos
- N1. When se registra un pago y no hay líneas vigentes con saldo a las que aplicarlo (o sobra una parte), the system shall conservar el pago completo y mostrar la parte sin aplicar como saldo a favor del pagador. · `anticipo_queda_como_saldo_a_favor` (QRX-022) · casos L5, L6 y L16
- N2. When se crea un cargo para un paciente con saldo a favor en pagos vigentes de pagador `paciente`, the system shall aplicar ese saldo a las líneas con responsable `paciente` del cargo nuevo, del pago vigente más antiguo al más nuevo y en el orden de las líneas, hasta agotar el saldo a favor o las líneas. **[propuesta: aplicación automática]** · `anticipo_se_aplica_al_primer_cargo`*, `pago_revertido_no_se_aplica` (QRX-022) · casos L6 a L8 y L18
- N3. The system shall cumplir en todo momento, por paciente y pagador: `pagos − aplicaciones = saldo a favor ≥ 0` (sumando todas las filas, reversos incluidos), y por cada pago vigente: `0 ≤ aplicaciones ≤ monto`; las aplicaciones de un pago revertido y de su reverso suman 0. · `saldo_a_favor_es_pagos_menos_aplicaciones` (QRX-022) · casos L10 y L18
- N4. If se intenta aplicar a una línea (por `POST /api/pagos/{id}/aplicaciones`, por anticipo automático o por reparto) un pago que no está vigente, the system shall no aplicarlo; si la petición es explícita responde 422 `pago_no_vigente` sin registrar nada. · `pago_revertido_no_se_aplica` (QRX-022) · caso L18

### Parcialidades
- Q1. When una línea vigente recibe varios pagos, the system shall dejar su saldo en importe menos la suma de lo aplicado, después de cada pago. · `parcialidades_dejan_saldo_correcto`* (QRX-022) · casos L4 y L9
- Q2. When la última parcialidad iguala el saldo, the system shall dejar el saldo exactamente en 0, sin residuo de centavos. · `parcialidades_dejan_saldo_correcto`* (QRX-022) · caso L9
- Q3. The system shall no calcular ni redondear el monto de ninguna parcialidad: cada monto lo captura una persona. (Un plan de pagos con fechas queda fuera de alcance.) · sin test propio

### Pagos duplicados
- D1. When llega una petición de pago con una llave `Idempotency-Key` ya usada por el mismo consultorio y el mismo cuerpo, the system shall devolver el pago original sin crear otro ni aplicar nada. · `reintento_con_la_misma_llave_no_duplica` (QRX-022) · caso L15
- D2. If la llave ya se usó con un cuerpo distinto, the system shall responder 409. · `misma_llave_con_otro_cuerpo_se_rechaza` (QRX-022)
- D3. If la petición de pago o de reverso no trae `Idempotency-Key`, the system shall responder 400. · `pago_sin_llave_de_idempotencia_se_rechaza` (QRX-022)
- D4. If ya existe un pago vigente del mismo paciente con la misma forma y la misma referencia normalizada (sin espacios en los extremos, espacios internos colapsados, mayúsculas), the system shall responder 409 con el id del pago existente y no aplicar nada. Un pago sin referencia (nula o vacía tras normalizar) nunca es duplicado de otro por esta regla: solo lo cubre la `Idempotency-Key` (D1). **[propuesta: alcance por paciente]** · `pago_duplicado_no_se_aplica_dos_veces`*, `pago_sin_referencia_no_es_duplicado` (QRX-022) · casos L14 y L19
- D5. When dos peticiones iguales llegan al mismo tiempo, the system shall registrar un solo pago. · `dos_peticiones_simultaneas_registran_un_pago` (QRX-022)
- D6. When un pago fue revertido, the system shall permitir registrar otro con la misma referencia. · `referencia_de_pago_revertido_se_puede_reusar` (QRX-022)

### Caja y corte por forma de pago
- K1. When un usuario con permiso abre la caja de hoy con un fondo en centavos ≥ 0, the system shall registrar fondo, quién y cuándo; if la caja de ese día ya tiene apertura, the system shall responder 409. · `apertura_registra_fondo_una_vez` (QRX-023)
- K2. The system shall calcular el esperado de cada forma de pago de un día como la suma de los pagos y reversos de ese día de caja con esa forma; en `efectivo` suma además el fondo (0 si no hubo apertura). · `corte_cuadra_por_forma_de_pago`* (QRX-023) · casos C1 y C5
- K3. When se cierra el corte con lo contado por forma, the system shall calcular `diferencia = contado − esperado` por forma, en centavos (negativa = faltante, positiva = sobrante), y registrar quién cerró y cuándo. · `diferencia_se_reporta_en_centavos`* (QRX-023) · casos C2 y C3
- K4. If alguna diferencia es distinta de 0 y el cierre no trae una nota, the system shall responder 422. **[propuesta]** · `diferencia_exige_nota` (QRX-023)
- K5. If se intenta cerrar otra vez, cambiar o borrar un corte cerrado, the system shall rechazarlo. · `corte_cerrado_no_se_modifica`* (QRX-023)
- K6. If se intenta registrar o revertir un pago cuando el día de caja actual ya está cerrado, the system shall responder 409 `corte_cerrado` sin registrar nada. · `pago_en_dia_cerrado_se_rechaza` (QRX-022; la tabla de cortes existe desde QRX-007) · caso C6
- K7. When se revierte un pago de un día ya cerrado, the system shall registrar el reverso en el día de caja actual y dejar intacto el corte anterior. · `reverso_no_cambia_un_corte_cerrado` (QRX-023) · caso C4
- K8. While un corte esté cerrado, the system shall devolver el mismo esperado que resulta de recalcularlo desde los pagos. · `corte_cerrado_coincide_con_el_libro` (QRX-023)
- K9. The system shall listar en el corte cada movimiento con forma, monto, hora y quién lo recibió. · `corte_lista_quien_cobro_cada_movimiento` (QRX-023)
- K10. If la fecha pedida es futura, the system shall responder 422; if es de un día sin movimientos ni apertura, the system shall devolver esperado 0 en todas las formas. · `corte_de_dia_sin_movimientos_es_cero` (QRX-023)

### Seguridad de cobros (amenazas en `plan.md`)
- X1. If un usuario pide, paga o revierte por id un cargo, pago, corte o trámite de otro consultorio, the system shall responder 404 sin cambios. · `cobros_de_otro_consultorio_responden_404` (QRX-022, QRX-023, QRX-021)
- X2. If una aplicación une un pago y una línea de pacientes distintos, the system shall responder 422. · `pago_no_se_aplica_a_linea_de_otro_paciente` (QRX-022)
- X3. The system shall no escribir en logs montos ligados a un paciente, conceptos, referencias ni nombres; solo ids. · `logs_de_cobros_no_llevan_montos_ni_referencias` (QRX-022)
- X4. If una petición trae más de {máximo de renglones} líneas o aplicaciones, the system shall responder 422. · `peticion_con_demasiadas_lineas_se_rechaza` (QRX-022)

### Trámite de aseguradora: estados
- E1. When se crea un trámite, the system shall dejarlo en `borrador` con modalidad (`pago_directo`, `programacion` o `reembolso`), paciente, aseguradora y caso. · `tramite_nace_en_borrador` (QRX-021)
- E2. If se pide una transición que no está en la tabla «Transiciones permitidas», the system shall responder 409 y dejar el estado y el historial como estaban. · `transicion_invalida_se_rechaza`* (QRX-021) · casos de la tabla «Transiciones inválidas»
- E3. If no se cumple la condición de la transición, the system shall responder 422 indicando qué falta, sin cambiar el estado. · `transicion_sin_condicion_cumplida_se_rechaza` (QRX-021)
- E4. If quien pide la transición no tiene el rol indicado en la tabla, the system shall responder 403. · `solo_el_rol_permitido_mueve_el_tramite` (QRX-021)
- E5. When una transición se acepta, the system shall agregar al historial estado anterior, estado nuevo, quién, cuándo, nota y los montos capturados; el historial no se edita ni se borra. · `cada_cambio_queda_en_el_historial` (QRX-021)
- E6. When dos transiciones llegan a la vez sobre el mismo trámite, the system shall aceptar una y rechazar la otra con 409. · `transiciones_simultaneas_aceptan_una` (QRX-021)
- E7. While un trámite esté en `cerrado`, the system shall rechazar toda transición. · `transicion_invalida_se_rechaza`* (QRX-021)
- E8. When un trámite cumple {plazo de alerta} en un mismo estado, the system shall crear un solo pendiente para la asistente por cada entrada a ese estado. · `tramite_detenido_crea_un_pendiente` (QRX-021)

### Trámite de aseguradora: reparto
- F1. When el trámite pasa a `autorizado`, the system shall calcular el reparto con la función de «Reparto» a partir de los montos capturados por una persona, y guardar entradas y resultado en el historial. · `reparto_separa_aseguradora_y_paciente`* (QRX-021) · casos R1 a R9
- F2. The system shall cumplir `aseguradora_paga + paciente_paga = total del cargo`, con todos los componentes ≥ 0. · `reparto_suma_el_total_del_cargo` (QRX-021) · casos R1 a R9
- F3. When el coaseguro se captura como porcentaje, the system shall calcularlo en aritmética entera con redondeo de medio centavo hacia arriba: `(base × puntos_base + 5000) // 10000`. · `coaseguro_redondea_medio_centavo_hacia_arriba` (QRX-021) · casos R2, R3, R8 y R9
- F4. If `autorizado` no cumple `0 < autorizado ≤ total del cargo`, o el coaseguro en monto excede la base, o algún monto no es un entero ≥ 0, the system shall responder 422 sin cambiar el estado. · `reparto_rechaza_montos_fuera_de_rango` (QRX-021) · casos R10 a R12
- F5. When se aplica el reparto a un cargo, the system shall, en una sola transacción, revertir las aplicaciones vigentes de sus líneas vigentes, revertir esas líneas, crear una línea por componente con importe > 0 (`aseguradora` con responsable aseguradora; `deducible`, `coaseguro` y `no_cubierto` con responsable paciente; en ese orden) y volver a aplicar los pagos vigentes liberados del paciente a las líneas nuevas; ninguna aplicación queda en una línea revertida. · `reparto_reescribe_las_lineas_del_cargo` (QRX-022) · casos T1 y T6
- F6. When se aplica otra vez el mismo reparto (las líneas vigentes del cargo ya son esos componentes), the system shall no cambiar nada. · `reparto_aplicado_dos_veces_no_cambia_nada` (QRX-022)
- F7. If el cargo tiene aplicaciones vigentes de pagos de la aseguradora antes del reparto, the system shall responder 409. · `reparto_con_pago_de_aseguradora_previo_se_rechaza` (QRX-022)
- F8. The system shall no aceptar de ninguna función de IA los montos `autorizado`, `deducible`, `coaseguro` ni el resultado del reparto: los captura una persona y los calcula código. · `montos_del_tramite_no_vienen_de_ia` (QRX-021)

## Máquina de estados del trámite
Estados (`IDEA.md` §5): `borrador`, `documentos_pendientes`, `enviado`, `en_revision`, `autorizado`, `rechazado`, `pagado`, `cerrado`. La secuencia sale de `IDEA.md`; **los regresos, las condiciones y los roles son [propuesta, sin verificar]**.

```text
borrador → documentos_pendientes → enviado → en_revision → autorizado → pagado → cerrado
                                             en_revision → rechazado  → cerrado

Regresos:       enviado | en_revision | rechazado → documentos_pendientes
                autorizado → en_revision            (corrección de captura)
Desistimiento:  borrador | documentos_pendientes → cerrado
```

### Transiciones permitidas
Rol: **A** asistente. Según la matriz de la spec 001 (propuesta), el médico solo lee los trámites. «Sistema» nunca cambia el estado por su cuenta: solo valida.

| # | De | A | Quién | Condición (si falla: 422) | Datos que se capturan |
|---|---|---|---|---|---|
| 1 | `borrador` | `documentos_pendientes` | A | Modalidad, aseguradora y póliza del paciente capturadas | — |
| 2 | `documentos_pendientes` | `enviado` | A | Checklist de la modalidad completo (QRX-021) | Fecha de envío |
| 3 | `enviado` | `en_revision` | A | Folio de la aseguradora capturado | Folio |
| 4 | `enviado` | `documentos_pendientes` | A | Nota obligatoria (qué pidió la aseguradora) | Nota |
| 5 | `en_revision` | `documentos_pendientes` | A | Nota obligatoria | Nota |
| 6 | `en_revision` | `autorizado` | A | Cargo ligado al trámite; montos válidos (F4) | `autorizado`, `deducible`, coaseguro (monto, o porcentaje y tope) |
| 7 | `en_revision` | `rechazado` | A | Motivo obligatorio | Motivo |
| 8 | `autorizado` | `en_revision` | A | Ninguna aplicación vigente de un pago de la aseguradora en el cargo; nota obligatoria (corrección de captura) | Nota |
| 9 | `autorizado` | `pagado` | A | Reparto aplicado al cargo y saldo de las líneas vigentes con responsable aseguradora = 0 (en `reembolso`: solo nota, ver abajo) | — |
| 10 | `rechazado` | `documentos_pendientes` | A | Nota obligatoria (reingreso) | Nota |
| 11 | `rechazado` | `cerrado` | A | — | — |
| 12 | `pagado` | `cerrado` | A | — | — |
| 13 | `borrador` o `documentos_pendientes` | `cerrado` | A | Motivo obligatorio (el paciente desiste) | Motivo |

Notas:
- `cerrado` es terminal. No hay reapertura: se crea otro trámite.
- En `rechazado`, las líneas vigentes con responsable `aseguradora` no cambian solas: una persona las revierte y las vuelve a crear con responsable `paciente` (B7).
- En modalidad `reembolso` la aseguradora le paga al paciente, no al consultorio **[sin verificar]**: todas las líneas quedan con responsable `paciente`, el reparto se guarda solo como información y no se aplica al libro, y la transición 9 solo exige una nota.
- El pago de la aseguradora mueve el libro, no el trámite: la asistente pasa a `pagado` cuando el libro ya lo permite.

### Transiciones inválidas (ejemplos para `transicion_invalida_se_rechaza`)
| De | A | Respuesta |
|---|---|---|
| `borrador` | `enviado` | 409 |
| `borrador` | `autorizado` | 409 |
| `documentos_pendientes` | `autorizado` | 409 |
| `enviado` | `autorizado` | 409 |
| `enviado` | `pagado` | 409 |
| `en_revision` | `pagado` | 409 |
| `autorizado` | `cerrado` | 409 |
| `autorizado` | `rechazado` | 409 |
| `rechazado` | `pagado` | 409 |
| `pagado` | `autorizado` | 409 |
| `cerrado` | cualquiera | 409 |
| cualquiera | el mismo estado | 409 |

## Reparto
`IDEA.md` §5: la aseguradora paga `autorizado − deducible − coaseguro`; el paciente paga el resto. Esta spec fija cómo se calcula con enteros. **La base del coaseguro, el tope y el caso deducible > autorizado son [propuesta, sin verificar]: dependen de cada póliza.** Por eso el modo por omisión es capturar el coaseguro como monto, tal como venga en la respuesta de la aseguradora.

Entradas (enteros en centavos, capturados por una persona): `T` total vigente del cargo ligado · `A` autorizado · `D` deducible · coaseguro como **monto** `C` o como **porcentaje** en puntos base `pb` (10 % = `1000`; 0 a 10000) con tope opcional.

```text
exigir   0 < A ≤ T ,  D ≥ 0
D_ef   = min(D, A)                      # el deducible no puede exceder lo autorizado
base   = A − D_ef
C      = monto capturado                # exige 0 ≤ C ≤ base
       | (base × pb + 5000) // 10000    # porcentaje: medio centavo hacia arriba, división entera
C      = min(C, tope)                   # solo si hay tope
aseguradora_paga = A − D_ef − C
no_cubierto      = T − A
paciente_paga    = D_ef + C + no_cubierto
```

Regla de redondeo: solo el coaseguro por porcentaje se redondea, una sola vez, al centavo más cercano, y medio centavo sube. Lo demás son sumas y restas de enteros; `aseguradora_paga` sale por resta, así que nunca se pierde ni se crea un centavo (`aseguradora_paga + paciente_paga = T`). Nunca se usan flotantes ni `round()`.

## Casos numéricos (ficticios, en centavos)
Estas filas son las aserciones de QRX-021, QRX-022 y QRX-023. Se calcularon con `python3` usando las fórmulas de arriba (script reproducible en `plan.md` §Verificación de los casos numéricos). Ningún monto es una tarifa real.

### Libro (QRX-022)
Salvo que se diga otra cosa: pagador `paciente`, líneas con responsable `paciente`, pagos sin aplicaciones explícitas.

| Caso | Dado | Cuando | Entonces | Test |
|---|---|---|---|---|
| L1 | Cargo de consulta: 1 × 80000 | Sin pagos | Total 80000 · saldo 80000 | `saldo_es_cargos_menos_pagos_aplicados` |
| L2 | L1 | Pago efectivo 80000 | Saldo 0 · saldo a favor 0 | `saldo_es_cargos_menos_pagos_aplicados` |
| L3 | Cargo: línea 1 = 2 × 35000, línea 2 = 1 × 80000 | Pago 50000 aplicado a la línea 1 | Total 150000 · saldo línea 1 = 20000 · saldo línea 2 = 80000 · saldo del cargo 100000 | `saldo_es_cargos_menos_pagos_aplicados` |
| L4 | Cargo de cirugía: 1 × 1200000 | Tres pagos de 400000 | Saldo tras cada pago: 800000, 400000, 0 | `parcialidades_dejan_saldo_correcto` |
| L5 | Cargo: 1 × 100000 | Pago 120000 | Aplicado 100000 · saldo 0 · saldo a favor 20000 | `anticipo_queda_como_saldo_a_favor` |
| L6 | Paciente sin cargos; pago 500000 | Se crea cargo 1 × 1200000 | Antes: saldo a favor 500000. Después: aplicado 500000 · saldo 700000 · saldo a favor 0 | `anticipo_se_aplica_al_primer_cargo` |
| L7 | Anticipo 500000 | Cargo 1 × 80000 y luego cargo 1 × 300000 | Tras el primero: saldo 0 · a favor 420000. Tras el segundo: saldo 0 · a favor 120000 | `anticipo_se_aplica_al_primer_cargo` |
| L8 | Anticipo 100000 (pagador paciente) | Cargo con línea 1 × 300000 responsable `aseguradora` y línea 1 × 300000 responsable `paciente` | Línea aseguradora: saldo 300000 (sin tocar). Línea paciente: saldo 200000 · a favor 0 | `anticipo_se_aplica_al_primer_cargo` |
| L9 | Cargo: 1 × 1000000 | Pagos 333334, 333333, 333333 | Saldo tras cada pago: 666666, 333333, 0 | `parcialidades_dejan_saldo_correcto` |
| L10 | L2 (cargo 80000 pagado) | Se revierte el pago con motivo | Saldo 80000 · saldo a favor 0 · existen 2 pagos: 80000 y −80000, ninguno vigente y ninguno con monto sin aplicar | `reverso_de_pago_restaura_el_saldo` |
| L11 | L3 después del pago (saldo línea 1 = 20000) | Pago 30000 con aplicación explícita de 30000 a la línea 1 | 422 · no se crea el pago · saldo línea 1 = 20000 | `aplicacion_no_excede_saldo_de_linea` |
| L12 | Cargo con línea 1 × 150000 responsable `paciente` | Pago 150000 de pagador `aseguradora` aplicado a esa línea | 422 · saldo 150000 | `deducible_lo_paga_el_paciente` |
| L13 | Cargo: líneas 1 × 80000 y 1 × 35000 (total 115000) | Se revierte la segunda línea | Total 80000 · saldo 80000 · el cargo tiene 3 líneas (80000, 35000, −35000) · saldo por línea: 80000, 0, 0 · solo la primera está vigente | `reverso_de_linea_la_deja_en_cero` |
| L14 | Cargo 1 × 250000; pago transferencia 250000 con referencia `TRF-0001` | Otro pago del mismo paciente, transferencia, referencia ` trf-0001 `, otra `Idempotency-Key` | 409 con el id del primero · saldo 0 (no −250000) · un solo pago · a favor 0 | `pago_duplicado_no_se_aplica_dos_veces` |
| L15 | Cargo 1 × 80000 | La misma petición de pago en efectivo 80000 dos veces con la misma `Idempotency-Key` | Ambas devuelven el mismo id · un solo pago · saldo 0 | `reintento_con_la_misma_llave_no_duplica` |
| L16 | L13 (línea 1 = 80000 vigente; línea 2 = 35000 revertida; reverso −35000) | Pago 115000 sin aplicaciones explícitas | Aplicado: 80000 a la línea 1, 0 a la línea 2, 0 al reverso · saldo del cargo 0 (no −35000) · saldo a favor 35000 | `linea_revertida_no_recibe_pagos` |
| L17 | L13 | Pago 35000 con aplicación explícita de 35000 a la línea 2 (revertida); y otro igual dirigido al reverso | 422 `linea_no_vigente` en ambos · no se crea ningún pago · saldo del cargo 80000 | `linea_revertida_no_recibe_pagos` |
| L18 | L10 (pago de 80000 revertido; saldo 80000) | Se crea otro cargo 1 × 80000; luego se pide aplicar 80000 del pago original, y del reverso, a la línea nueva | Al crear el cargo no se aplica nada: saldo de la línea nueva 80000 · saldo del paciente 160000 · saldo a favor 0. Las dos aplicaciones: 422 `pago_no_vigente`, sin cambios. Revertir otra vez el pago original: 409 | `pago_revertido_no_se_aplica` |
| L19 | Cargo 1 × 160000; pago en efectivo 80000 sin referencia | Otro pago en efectivo 80000 sin referencia, del mismo paciente, con otra `Idempotency-Key` | 201 · dos pagos · saldo 0 · saldo a favor 0 | `pago_sin_referencia_no_es_duplicado` |

### Reparto (QRX-021)
`pb` = puntos base. Las columnas de `D_ef` a `paciente_paga` son el resultado esperado; la última comprueba F2.

| Caso | T | A | D | Coaseguro | Tope | D_ef | base | C | aseguradora_paga | no_cubierto | paciente_paga | Suma o error |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| R1 | 4500000 | 4500000 | 1500000 | 1000 pb | — | 1500000 | 3000000 | 300000 | 2700000 | 0 | 1800000 | 4500000 |
| R2 | 3333333 | 3333333 | 1000001 | 1000 pb | — | 1000001 | 2333332 | 233333 | 2099999 | 0 | 1233334 | 3333333 |
| R3 | 2000005 | 2000005 | 0 | 1000 pb | — | 0 | 2000005 | 200001 | 1800004 | 0 | 200001 | 2000005 |
| R4 | 10000000 | 10000000 | 2000000 | 1000 pb | 500000 | 2000000 | 8000000 | 500000 | 7500000 | 0 | 2500000 | 10000000 |
| R5 | 4500000 | 4000000 | 1500000 | monto 250000 | — | 1500000 | 2500000 | 250000 | 2250000 | 500000 | 2250000 | 4500000 |
| R6 | 1200000 | 1000000 | 1500000 | 1000 pb | — | 1000000 | 0 | 0 | 0 | 200000 | 1200000 | 1200000 |
| R7 | 4500000 | 4500000 | 0 | monto 0 | — | 0 | 4500000 | 0 | 4500000 | 0 | 0 | 4500000 |
| R8 | 1234567 | 1234567 | 234568 | 2000 pb | — | 234568 | 999999 | 200000 | 799999 | 0 | 434568 | 1234567 |
| R9 | 2000004 | 2000004 | 0 | 1000 pb | — | 0 | 2000004 | 200000 | 1800004 | 0 | 200000 | 2000004 |
| R10 | 4500000 | 4600000 | 0 | monto 0 | — | — | — | — | — | — | — | 422 (A > T) |
| R11 | 4500000 | 4500000 | 1500000 | monto 3000001 | — | — | — | — | — | — | — | 422 (C > base) |
| R12 | 4500000 | 0 | 0 | monto 0 | — | — | — | — | — | — | — | 422 (A = 0) |

Qué prueba cada uno: R1 caso de referencia · R2 el porcentaje da 233333.2 y baja · R3 da 200000.5 y sube · R9 da 200000.4 y baja · R8 da 199999.8 y sube · R4 tope · R5 autorizado menor que el cargo y coaseguro en monto · R6 deducible mayor que lo autorizado · R7 sin deducible ni coaseguro.

### Caso de referencia de punta a punta (QRX-021 + QRX-022; `IDEA.md` §3 y paso 6)
Colecistectomía laparoscópica, paciente ficticia, pago directo. Usa R1.

| Paso | Cuando | Entonces | Test |
|---|---|---|---|
| T1 | Cargo de cirugía ligado al trámite: 1 × 4500000 «Honorarios quirúrgicos», responsable `aseguradora`. El trámite pasa a `autorizado` con A = 4500000, D = 1500000, coaseguro 1000 pb, y se aplica el reparto | El cargo tiene 5 líneas: la original 4500000 (revertida), su reverso −4500000, y tres vigentes: `aseguradora` 2700000 (responsable aseguradora), `deducible` 1500000 y `coaseguro` 300000 (responsable paciente). Saldo por línea, en ese orden: 0, 0, 2700000, 1500000, 300000. Total 4500000 · saldo aseguradora 2700000 · saldo paciente 1800000 | `reparto_reescribe_las_lineas_del_cargo` |
| T2 | Se intenta pasar el trámite a `pagado` | 422: el saldo de la aseguradora es 2700000 | `transicion_sin_condicion_cumplida_se_rechaza` |
| T3 | Pago de pagador `aseguradora`, transferencia, 2700000, referencia `AXA-FICTICIA-001`, sin aplicaciones explícitas | Los 2700000 se aplican a la línea vigente `aseguradora`; a la original revertida y a su reverso, 0. Saldo por línea (original, reverso, `aseguradora`, `deducible`, `coaseguro`): 0, 0, 0, 1500000, 300000. Saldo aseguradora 0 · saldo paciente 1800000 · saldo del cargo 1800000. Un segundo pago de 2700000 dirigido a la línea original: 422 `linea_no_vigente` | `linea_revertida_no_recibe_pagos`, `saldo_es_cargos_menos_pagos_aplicados` |
| T4 | Pago de pagador `aseguradora` por 1800000 aplicado a las líneas `deducible` (1500000) y `coaseguro` (300000) | 422 · saldos sin cambio | `deducible_lo_paga_el_paciente` |
| T5 | Pago de pagador `paciente`, transferencia, 1800000, referencia `TRF-FICTICIA-002` | Se aplican 1500000 a `deducible` y 300000 a `coaseguro` · saldo por línea: 0, 0, 0, 0, 0 · saldo del cargo 0 · saldo a favor 0 · el trámite ya puede pasar a `pagado` y luego a `cerrado` | `deducible_lo_paga_el_paciente` |
| T6 | Variante: antes de T1 la paciente dio un anticipo de 500000 y el cargo tenía además una línea 1 × 500000 responsable `paciente` ya cubierta por ese anticipo (T = 5000000; A = 4500000, D = 1500000, 1000 pb) | Tras el reparto: `aseguradora` 2700000, `deducible` 1500000, `coaseguro` 300000, `no_cubierto` 500000. El anticipo (pago vigente) queda aplicado a `deducible` (500000), ya no a la línea revertida. Saldo por línea vigente (`aseguradora`, `deducible`, `coaseguro`, `no_cubierto`): 2700000, 1000000, 300000, 500000 · saldo paciente 1800000 · saldo a favor 0 · el pago original no cambia ni aparece otra vez en el corte | `reparto_reescribe_las_lineas_del_cargo` |

### Corte (QRX-023)
Formas de pago: `efectivo`, `tarjeta`, `transferencia`, `cheque`. Día D con fondo 200000 y estos movimientos, en orden: efectivo 80000 · efectivo 80000 · tarjeta 150000 · transferencia 2700000 (aseguradora) · transferencia 1800000 (paciente) · reverso del segundo efectivo (−80000).

Esperado del día D: efectivo 200000 + 80000 + 80000 − 80000 = **280000** · tarjeta **150000** · transferencia **4500000** · cheque **0**. Cobrado neto del día sin fondo: 4730000.

| Caso | Dado | Cuando | Entonces | Test |
|---|---|---|---|---|
| C1 | Día D | Cierre con contado: efectivo 280000, tarjeta 150000, transferencia 4500000, cheque 0 | Diferencias 0, 0, 0, 0 · queda quién cerró | `corte_cuadra_por_forma_de_pago` |
| C2 | Día D | Contado efectivo 275000 (lo demás igual), con nota | Diferencia efectivo −5000 (faltante); las demás 0 | `diferencia_se_reporta_en_centavos` |
| C3 | Día D | Contado efectivo 281000 y transferencia 4400000, con nota | Diferencias: efectivo +1000, transferencia −100000, tarjeta 0, cheque 0 | `diferencia_se_reporta_en_centavos` |
| C4 | Día 1: fondo 100000, pago efectivo 80000, corte cerrado (esperado efectivo 180000). Día 2: fondo 100000 | En el día 2 se revierte el pago del día 1 y se cobra efectivo 35000 | Día 2: esperado efectivo 55000. Día 1: esperado efectivo sigue en 180000 y el corte no cambia | `reverso_no_cambia_un_corte_cerrado` |
| C5 | Día con fondo 150000 y sin movimientos | Se consulta el corte | Esperado: efectivo 150000; tarjeta, transferencia y cheque 0 | `corte_cuadra_por_forma_de_pago` |
| C6 | Día D cerrado (C1) | Se intenta registrar un pago ese mismo día | 409 `corte_cerrado` · no hay pago nuevo · el esperado no cambia | `pago_en_dia_cerrado_se_rechaza` |
| C7 | Día D cerrado con C2 | Se intenta cerrar otra vez con contado 280000 | Rechazado · la diferencia registrada sigue en −5000 | `corte_cerrado_no_se_modifica` |

## Parámetros [propuesta, sin verificar]
Ninguno sale de `IDEA.md`. Se configuran por entorno o por consultorio.

| Parámetro | Propuesta |
|---|---|
| Formas de pago | `efectivo`, `tarjeta`, `transferencia`, `cheque` |
| {monto máximo} por línea o pago | 100000000000 centavos (mil millones de pesos); solo evita capturas absurdas |
| Zona horaria del día de caja | `America/Mexico_City`, una por consultorio |
| Vigencia de una `Idempotency-Key` | 24 h |
| {máximo de renglones} por petición | 100 líneas o aplicaciones |
| {plazo de alerta} por estado | `documentos_pendientes` 3 días · `enviado` 2 días · `en_revision` 5 días · `autorizado` (sin pago) 30 días |

## Non-functional
- Dinero: enteros en centavos en la base, la API y la interfaz; la pantalla solo da formato. Ningún `float` en el camino (principio 5).
- IA: ninguna función de IA escribe ni propone montos, saldos, repartos o cortes (principio 4).
- Cobertura: 100 % en libro, caja y trámites (`PROJECT.md`).
- Privacidad: en logs y eventos solo ids; nunca nombres, conceptos, referencias bancarias ni montos ligados a un paciente (principio 6). Ningún dato real en desarrollo ni pruebas.
- Aislamiento: todas las tablas llevan `consultorio_id` con RLS (spec 001, ADR 0003).
- Latencia: `POST /api/pagos` y `GET /api/caja/corte` dentro del p95 de 300 ms propuesto en `PROJECT.md`, con 10 000 pagos en el consultorio **[propuesta]**.
- Accesibilidad: saldo, corte y trámite cumplen WCAG 2.2 AA a 390 px y en escritorio; faltante y sobrante no se distinguen solo por color.

## Out of scope
- Pagos en línea o pasarela, y timbrado de CFDI (`IDEA.md` §9). El cotejo de facturas es de QRX-029; esta spec solo le entrega el total del cargo y los totales por responsable.
- Impuestos: no se calcula IVA. `IDEA.md` §10 cita que los honorarios médicos de persona física están exentos; otros conceptos quedan como pregunta abierta.
- Descuentos, devoluciones parciales, notas de crédito y comisiones de la terminal de tarjeta.
- Planes de pago con fechas y recordatorios de cobro.
- Otros movimientos de caja (gastos, retiros, depósitos al banco) y más de un turno o caja por día.
- Dividir una línea que ya tiene un pago parcial de la aseguradora (pago menor al autorizado).
- Integración directa con aseguradoras u hospitales (`IDEA.md` §9); el checklist y el informe médico son de QRX-021.
- Recibos impresos con folio.

## Open questions
- [ ] ¿Sobre qué se calcula el coaseguro (aquí: autorizado − deducible), existe tope, y qué pasa si el deducible es mayor que lo autorizado? Depende de cada póliza; sin verificar. · responde el cliente
- [ ] En pago directo, ¿el deducible y el coaseguro de los honorarios se le cobran al paciente en el consultorio, como dice `IDEA.md` §3, o los retiene el hospital? Sin verificar. · responde el médico piloto
- [ ] En `programacion` y `reembolso`, ¿a quién le paga la aseguradora? Aquí: `reembolso` no pasa por el libro del consultorio. Sin verificar. · responde el cliente
- [ ] ¿La aseguradora puede autorizar más que lo cobrado (A > T)? Aquí se rechaza y se corrige primero el cargo. · responde el médico piloto
- [ ] ¿Un depósito de la aseguradora puede cubrir a varios pacientes con una sola referencia? Por eso el duplicado se detecta por paciente. Sin verificar. · responde el cliente
- [ ] ¿El anticipo se aplica solo al siguiente cargo, o debe poder reservarse para una cirugía? Aquí: automático. · responde el médico piloto
- [ ] ¿Quién puede revertir un pago? Aquí: la asistente (matriz de la spec 001), con motivo y aviso al médico. ¿Debe aprobarlo el médico? · responde el médico piloto
- [ ] ¿El médico también cobra y cierra caja? La matriz de la spec 001 le da leer y crear en cargos y pagos, y solo leer en caja y trámites. · responde el médico piloto
- [ ] ¿Qué formas de pago usa el consultorio? ¿Hace falta separar débito y crédito? · responde el cliente
- [ ] Si se cobra después de cerrar el corte del día, ¿se permite un segundo corte o el pago espera al día siguiente? Aquí: se rechaza. · responde el cliente
- [ ] ¿Se registran gastos y retiros de caja? Sin ellos, el efectivo contado no cuadra los días que haya alguno. · responde el cliente
- [ ] ¿Se cobran conceptos con IVA (por ejemplo, insumos)? · responde el cliente
- [ ] ¿Hay devoluciones parciales de anticipos? Aquí solo existe el reverso total. · responde el cliente
- [ ] ¿Se aceptan los plazos de alerta y los regresos de estado propuestos? · responde Cristopher
