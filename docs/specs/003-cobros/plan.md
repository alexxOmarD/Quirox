# Plan 003 · Cargos, pagos, caja y aseguradoras

Acompaña a `spec.md` (criterios y casos numéricos) y al ADR 0006 (por qué el libro es de solo agregar). Lo que aquí es decisión de diseño es **[propuesta]** hasta que un humano apruebe la spec. Todos los montos son enteros en centavos.

## Design
Tres servicios, uno por tarea, que no se importan entre sí: se comunican por las tablas que crea QRX-007. Así QRX-021 y QRX-022 pueden avanzar en paralelo.

| Servicio | Tarea | Hace | Lee de otros |
|---|---|---|---|
| `app/services/libro.py` | QRX-022 | Cargos, líneas, pagos, aplicaciones, reversos, saldos derivados, aplicar el reparto al cargo | `cortes` (¿el día está cerrado?) · `tramites` (montos autorizados) |
| `app/services/caja.py` | QRX-023 | Apertura, esperado por forma, cierre del corte | `pagos` (solo lectura) |
| `app/services/tramites.py` | QRX-021 | Máquina de estados, historial, función pura `repartir`, alertas | Saldos del libro por consulta SQL de solo lectura |

**Libro (ADR 0006).** Cuatro tablas de solo agregar: `cargos`, `lineas_cargo`, `pagos`, `aplicaciones`. Corregir es insertar un reverso de signo contrario con `revierte_id`. Los saldos agregados (cargo, paciente, responsable, saldo a favor) son `SUM(importe de líneas) − SUM(aplicaciones)` y `SUM(pagos) − SUM(aplicaciones)` sin filtros, porque los reversos ya restan. Eso solo es correcto si se cumple la **regla de vigencia**: una fila es vigente si `revierte_id IS NULL` y ninguna otra fila la revierte; solo una línea vigente puede ser destino de una aplicación y solo un pago vigente puede ser su origen. Todo código que recorra líneas o pagos uno por uno (destino automático, anticipos, reparto, saldo por línea, monto sin aplicar por pago) filtra por vigencia; una fila revertida y su reverso valen 0. Se descartó guardar el saldo en una columna (puede divergir de sus movimientos) y marcar filas como anuladas (obliga a `UPDATE` y a filtrar en cada suma).

**Registrar un pago** (`POST /api/pagos`), en una transacción:
1. Validar el esquema (enteros estrictos) y la `Idempotency-Key`; si la llave existe con la misma huella, devolver el pago original.
2. Calcular `fecha_caja` con el reloj del servidor en la zona del consultorio. Tomar el candado compartido de caja `(consultorio, fecha_caja)`; si existe corte de ese día: 409 `corte_cerrado`.
3. Tomar el candado exclusivo del libro del paciente. Buscar un pago vigente con la misma forma y `referencia_norm`: si existe, 409 `pago_duplicado`.
4. Insertar la llave, el pago y sus aplicaciones (explícitas, o automáticas según P3), comprobando que cada línea de destino esté vigente (B10), que ninguna quede con saldo negativo y que pagador = responsable. Las aplicaciones automáticas recorren solo líneas vigentes.
5. Entregar a la bitácora y publicar `pago.registrado`.

**Candados.** `pg_advisory_xact_lock` con llaves derivadas de `('caja', consultorio_id, fecha)` y `('libro', paciente_id)`, siempre en ese orden. Los pagos toman el de caja en modo compartido y el cierre del corte en exclusivo: un pago nunca entra a un día mientras se cierra. Se usa candado consultivo porque `quirox_app` no tiene `UPDATE` sobre el libro (y `SELECT … FOR UPDATE` lo exigiría).

**Corte.** El esperado se calcula con una sola consulta agrupada por forma sobre `pagos` del día. Al cerrar se inserta el corte con una copia de esperado, contado y diferencia por forma. Esa copia es el acta del cierre, no un saldo vivo: como K6 impide pagos en un día cerrado, recalcular siempre da lo mismo (K8 lo prueba).

**Trámite.** Tabla `tramites` con estado mutable y `tramite_historial` de solo agregar. La transición es un `UPDATE … WHERE id = :id AND estado = :de AND version = :v`; cero filas = 409. Las transiciones 8 y 9 toman además el candado del libro del paciente para leer saldos estables.

**Reparto.** `repartir(T, A, D, coaseguro) → componentes` es una función pura con enteros (`spec.md` §Reparto) en `tramites.py`. Al autorizar, el resultado se guarda en la fila del trámite y en el historial. El libro lo lleva al cargo con `POST /api/cargos/{id}/reparto`, que lee esos montos de `tramites`; la pantalla del trámite lo llama justo después de autorizar. Se descartó que el servicio de trámites escriba en el libro: acoplaría dos tareas paralelas y dos dueños de las mismas tablas.

**IA.** Ningún endpoint de esta spec acepta sugerencias de IA. Los esquemas de entrada no tienen campo para ello.

## Data and migrations
QRX-022, 023 y 021 **no** tienen `migrations/` ni `app/models/` en sus Paths: son de QRX-007. La migración inicial debe incluir lo siguiente. Dinero: `BIGINT`. Todas las tablas: `id UUID`, `consultorio_id NOT NULL`, RLS forzado y llaves foráneas compuestas `(consultorio_id, x_id)` (ADR 0003).

| Tabla | Campos | Restricciones |
|---|---|---|
| `cargos` | paciente_id, origen_tipo (`consulta`\|`cirugia`), origen_id, creado_por, creado_en | Solo agregar |
| `lineas_cargo` | cargo_id, posicion, concepto, descripcion_interna, cantidad `INT`, precio_centavos, responsable (`paciente`\|`aseguradora`), componente (nulo \| `aseguradora`\|`deducible`\|`coaseguro`\|`no_cubierto`), revierte_id, motivo, creada_por, creada_en | `precio_centavos >= 0` · normal: `revierte_id IS NULL AND cantidad > 0` · reverso: `revierte_id IS NOT NULL AND cantidad < 0 AND motivo IS NOT NULL` · `UNIQUE (revierte_id)` · solo agregar |
| `pagos` | paciente_id, pagador (`paciente`\|`aseguradora`), forma, monto_centavos, referencia, referencia_norm, comprobante_documento_id, fecha_caja `DATE`, recibido_por `NOT NULL`, recibido_en, revierte_id, motivo | normal: `monto_centavos > 0` · reverso: `monto_centavos < 0` con `revierte_id` y `motivo` · `UNIQUE (revierte_id)` · índice `(consultorio_id, fecha_caja, forma)` · índice `(consultorio_id, paciente_id, forma, referencia_norm)` · solo agregar |
| `aplicaciones` | pago_id, linea_id, monto_centavos, revierte_id, creada_por, creada_en | `monto_centavos <> 0`; negativo solo con `revierte_id` · `UNIQUE (revierte_id)` · índices por `linea_id` y `pago_id` · solo agregar |
| `llaves_idempotencia` | llave, usuario_id, operacion, huella (SHA-256 del cuerpo canónico), recurso_id, creada_en | `UNIQUE (consultorio_id, llave)` · solo agregar |
| `cajas_aperturas` | fecha, fondo_centavos, abierta_por, abierta_en | `fondo_centavos >= 0` · `UNIQUE (consultorio_id, fecha)` · solo agregar |
| `cortes` | fecha, cerrado_por `NOT NULL`, cerrado_en, nota | `UNIQUE (consultorio_id, fecha)` · solo agregar |
| `cortes_formas` | corte_id, forma, esperado_centavos, contado_centavos, diferencia_centavos | `contado_centavos >= 0` · `diferencia_centavos = contado_centavos − esperado_centavos` · `UNIQUE (corte_id, forma)` · solo agregar |
| `tramites` | paciente_id, caso_id, aseguradora, modalidad, estado, estado_desde, folio, cargo_id, autorizado_centavos, deducible_centavos, coaseguro_modo (`monto`\|`pb`), coaseguro_pb, coaseguro_tope_centavos, coaseguro_centavos, aseguradora_paga_centavos, paciente_paga_centavos, version | `estado` en los 8 valores · montos `>= 0` o nulos · `UNIQUE (consultorio_id, cargo_id)` · mutable |
| `tramite_historial` | tramite_id, de, a, por `NOT NULL`, en, nota, datos `JSONB` (solo enteros e ids) | Solo agregar |

- **Solo agregar** significa: `quirox_app` recibe `SELECT, INSERT` y nada más sobre esa tabla. Sobre `tramites`: `SELECT, INSERT, UPDATE`. Ninguna tabla de esta spec concede `DELETE`.
- La regla de vigencia (B10, N4) tampoco es una restricción declarativa: la comprueba el servicio bajo el candado del libro del paciente, y la comprobación periódica de «Observability» busca aplicaciones cuya línea o pago no esté vigente.
- El duplicado por referencia (D4) no puede ser un índice único, porque «vigente» depende de que exista o no un reverso; lo comprueba el servicio bajo el candado del libro del paciente. La llave de idempotencia sí es un índice único.
- `referencia_norm` = referencia sin espacios en los extremos, con espacios internos colapsados y en mayúsculas; nula si no hay referencia o queda vacía. Una `referencia_norm` nula nunca cuenta como duplicado.
- La purga de `llaves_idempotencia` (más de 24 h) es una tarea de operación con `quirox_owner`, no de la aplicación.
- Las entidades `Caja.movimientos[]` y `TrámiteAseguradora.historial[]` de `IDEA.md` §6 no son columnas: los movimientos son los `pagos` del día y el historial es `tramite_historial`.
- Migración: es la inicial, reversible (`downgrade` borra las tablas). Con datos reales, todo cambio posterior es expand → migrate → contract y nunca reescribe filas del libro.

## Contracts
Rutas fijadas por `IDEA.md` §4: `POST /api/pagos`, `GET /api/caja/corte?fecha=`, `GET /api/tramites/{id}/checklist`. Las demás son **[propuesta]** para `docs/contracts/api.md` (QRX-007). Todas exigen sesión, toman usuario y consultorio de la sesión (spec 001) y rechazan campos extra. Recurso de otro consultorio: 404.

| Endpoint | Tarea | Entrada | Respuesta |
|---|---|---|---|
| `POST /api/cargos` | 022 | paciente_id, origen{tipo, id}, lineas[{concepto, descripcion_interna?, cantidad, precio_centavos, responsable}] | 201 cargo con saldos · 422 |
| `GET /api/cargos/{id}` | 022 | — | Líneas, aplicaciones, `total_centavos`, `saldo_centavos`, totales y saldos por responsable |
| `POST /api/cargos/{id}/lineas` | 022 | línea | 201 |
| `POST /api/lineas/{id}/revertir` | 022 | motivo | 201 · 409 |
| `POST /api/cargos/{id}/reparto` | 022 | — (lee el trámite autorizado ligado) | 200 cargo · 409 |
| `GET /api/pacientes/{id}/estado-cuenta` | 022 | — | Cargos, pagos, saldo por responsable, saldo a favor por pagador |
| `POST /api/pagos` | 022 | Cabecera `Idempotency-Key` (UUID). paciente_id, pagador, forma, monto_centavos, referencia?, comprobante_documento_id?, aplicaciones?[{linea_id, monto_centavos}] | 201 pago · 200 repetición · 400 sin llave · 409 `pago_duplicado` {pago_id} · 409 `corte_cerrado` · 409 `llave_reutilizada` · 422 |
| `POST /api/pagos/{id}/revertir` | 022 | `Idempotency-Key`, motivo | 201 pago de reverso · 409 |
| `POST /api/pagos/{id}/aplicaciones` | 022 | aplicaciones[] (usa el saldo a favor de un pago **vigente** sobre líneas **vigentes**) | 201 · 422 `pago_no_vigente` · 422 `linea_no_vigente` · 422 |
| `POST /api/caja/apertura` | 023 | fecha (el día que muestra la pantalla), fondo_centavos | 201 · 409 `caja_ya_abierta` · 409 `corte_cerrado` · 422 `cambio_el_dia` si no es hoy |
| `GET /api/caja/corte?fecha=AAAA-MM-DD` | 023 | — | fondo_centavos, por forma {esperado_centavos, contado_centavos?, diferencia_centavos?}, movimientos[], version, cerrado_por?, cerrado_en? · 422 `fecha_futura` |
| `POST /api/caja/corte` | 023 | fecha, contado[{forma, contado_centavos}], nota?, version? (la que devolvió el corte que se vio) | 201 · 409 `corte_cerrado` · 409 `corte_cambio` · 422 |
| `POST /api/tramites` · `GET /api/tramites/{id}` | 021 | paciente_id, caso_id, aseguradora, modalidad | 201 / trámite con historial y reparto |
| `POST /api/tramites/{id}/transiciones` | 021 | a, nota?, datos? (folio; autorizado_centavos, deducible_centavos, coaseguro{modo, valor, tope_centavos?}; cargo_id) | 200 · 403 · 409 · 422 |

- **Montos en JSON:** enteros. Los esquemas usan enteros estrictos: `800.0`, `"80000"`, negativos y valores sobre el máximo dan 422. Los campos de dinero terminan en `_centavos`.
- **Errores:** `{codigo, detalle}` sin datos del paciente. Códigos: `pago_duplicado`, `corte_cerrado`, `llave_reutilizada`, `aplicacion_excede_saldo`, `linea_no_vigente`, `pago_no_vigente`, `pagador_no_coincide`, `ya_revertido`, `transicion_invalida`, `condicion_no_cumplida`, `autorizado_fuera_de_rango`, `coaseguro_excede_base`, `caja_ya_abierta`, `corte_cambio`, `cambio_el_dia`, `contado_incompleto`, `falta_nota`, `fecha_futura`. Las tres rutas de caja y las que leen o cambian la cuenta de un paciente responden 503 `ocupado` si el candado no se libera a tiempo; se puede reintentar.
- **Evento `pago.registrado`** (catálogo de QRX-007, transporte de QRX-010): `{evento_id, pago_id, paciente_id, es_reverso}`. Sin montos, nombres ni referencias; el cliente vuelve a pedir el estado de cuenta. Un reverso publica el mismo evento con el id del pago de reverso.
- **Permisos** (matriz de la spec 001, propuesta): asistente crea cargos, pagos, reversos, apertura, corte y transiciones; médico lee todo y crea cargos y pagos. Cada endpoint declara `requiere(recurso, accion)`.
- **Bitácora** (QRX-011), con ids y sin montos del paciente en texto libre: `cargo_creado`, `linea_revertida`, `pago_registrado`, `pago_revertido`, `pago_duplicado_rechazado`, `reparto_aplicado`, `caja_abierta`, `corte_cerrado`, `tramite_transicion`.
- **Para QRX-029 (facturas):** `GET /api/cargos/{id}` entrega `total_centavos` y los totales por responsable; con eso compara el total del CFDI. Qué total corresponde a cada factura lo decide QRX-029.
- **Para QRX-021:** saldo de la aseguradora de un cargo = `SUM(importe)` de sus líneas con responsable `aseguradora` − `SUM(aplicaciones)` a esas líneas (todas las filas: los reversos restan y, por B5 y B10, una línea revertida nunca tiene aplicaciones). Es una consulta de solo lectura; no importa `libro.py`.

**Consumidores afectados:** QRX-007 (tablas, permisos de base, payload del evento), QRX-021, QRX-022, QRX-023, QRX-029, QRX-011 (eventos de bitácora).

## Threat model (STRIDE)
Activos: los montos, quién cobró, y que cada pago exista una sola vez. Actores: un usuario del consultorio que se equivoca o que quiere quedarse con efectivo; un usuario de otro consultorio; un cliente que reintenta; alguien con acceso a los logs.

| Threat | Vector | Mitigation | Test |
|---|---|---|---|
| Spoofing | Registrar un pago a nombre de otro usuario enviando `recibido_por`; usar la sesión de otro | Quién cobra sale solo de la sesión (spec 001); el esquema rechaza `recibido_por`, `fecha_caja` y `consultorio_id` del cliente; 2FA del médico (QRX-030) | `pago_registra_quien_cobro_desde_la_sesion` |
| Tampering (**alteración de montos**) | Editar o borrar un pago, una línea o un corte ya registrados; cambiar el precio después de cobrar; mandar un saldo o un total calculado en el cliente; decimales o negativos para descuadrar; aplicar de más a una línea; cambiar lo autorizado después del pago de la aseguradora; que una IA proponga un monto | Tablas de solo agregar: `quirox_app` sin `UPDATE` ni `DELETE`; corrección solo por reverso con motivo y autor; saldos y cortes siempre derivados en el servidor, nunca aceptados del cliente; enteros estrictos y `CHECK` de signo en la base; candado por paciente y tope al saldo de la línea; solo líneas y pagos vigentes reciben o dan aplicaciones (una línea revertida no absorbe un depósito y un pago revertido no paga nada); transición 8 bloqueada si ya hay pago de la aseguradora; corte cerrado inmutable y comprobado contra el libro; ningún campo de IA en los esquemas | `libro_no_permite_editar_ni_borrar`, `monto_no_entero_se_rechaza`, `saldo_de_linea_nunca_es_negativo`, `linea_revertida_no_recibe_pagos`, `pago_revertido_no_se_aplica`, `corte_cerrado_no_se_modifica`, `corte_cerrado_coincide_con_el_libro`, `montos_del_tramite_no_vienen_de_ia` |
| Repudiation (**repudio de quién cobró**) | «Yo no recibí ese efectivo»; revertir un pago para quedarse el dinero; cerrar el corte con faltante sin dejar rastro; mover un trámite sin autor | `recibido_por`, `creada_por`, `cerrado_por` y `por` son `NOT NULL` y salen de la sesión; cuenta por persona (spec 001); todo reverso exige motivo, queda como movimiento negativo visible en el corte del día y va a la bitácora de solo agregar (QRX-011); la diferencia del corte se guarda con nota y autor; historial del trámite de solo agregar | `pago_registra_quien_cobro_desde_la_sesion`, `reverso_exige_motivo`, `corte_lista_quien_cobro_cada_movimiento`, `diferencia_exige_nota`, `cada_cambio_queda_en_el_historial` |
| Information disclosure | Ver cargos o cortes de otro consultorio; montos, referencias bancarias o nombres en logs, errores o eventos; ids adivinables | RLS y filtro por consultorio (ADR 0003); 404 para lo ajeno; eventos y logs solo con ids; errores sin datos del paciente; ids UUID; `Cache-Control: no-store` | `cobros_de_otro_consultorio_responden_404`, `pago_publica_evento_sin_datos_del_paciente`, `logs_de_cobros_no_llevan_montos_ni_referencias` |
| Denial of service | Ráfaga de pagos o de cortes; cuerpo con miles de líneas o aplicaciones; candado retenido; bloquear la caja cerrando el corte a media jornada | Límite de tasa por sesión; máximo de renglones por petición (X4); candados de transacción con `lock_timeout`; listas paginadas; el cierre exige permiso de caja y queda con autor | `peticion_con_demasiadas_lineas_se_rechaza` |
| Elevation of privilege | Un rol sin permiso cobra, revierte o mueve el trámite; el cliente elige `consultorio_id`; aplicar un pago a una línea de otro paciente o consultorio | Matriz de permisos en el servidor, negar por omisión (spec 001); llaves foráneas compuestas; el servicio exige que pago y línea sean del mismo paciente | `solo_el_rol_permitido_mueve_el_tramite`, `pago_no_se_aplica_a_linea_de_otro_paciente` |
| **Idempotencia de pagos** (transversal: tampering por repetición) | Doble clic; reintento del cliente tras un corte de red; dos pestañas; la asistente captura dos veces el mismo depósito; reusar una llave con otro monto; repetir un reverso | `Idempotency-Key` obligatoria con índice único por consultorio y huella del cuerpo: misma llave y cuerpo devuelve el original, otro cuerpo da 409; duplicado por paciente + forma + referencia normalizada bajo candado; `UNIQUE (revierte_id)` impide revertir dos veces; reparto idempotente | `reintento_con_la_misma_llave_no_duplica`, `misma_llave_con_otro_cuerpo_se_rechaza`, `pago_duplicado_no_se_aplica_dos_veces`, `dos_peticiones_simultaneas_registran_un_pago`, `no_se_revierte_dos_veces`, `reparto_aplicado_dos_veces_no_cambia_nada` |

**Riesgos que quedan:**
- Quien cobra en efectivo y no lo registra no deja rastro en el sistema; solo lo detecta el conteo físico o el paciente. Fuera del alcance técnico.
- La misma persona puede cobrar, revertir y cerrar el corte. El reverso es visible y tiene autor, pero no hay doble autorización (pregunta abierta en `spec.md`).
- `quirox_owner` (migraciones) sí puede alterar el libro. Mitigación: ese rol no lo usa la aplicación, y los respaldos (RPO 1 h) permiten comparar. Una cadena de hashes por fila se descartó por ahora (ADR 0006).
- Dos pagos en efectivo iguales, hechos a propósito con llaves distintas, no se distinguen de un duplicado: el efectivo no tiene referencia. Se detecta en el corte.
- Un duplicado capturado en otro paciente no se detecta (alcance por paciente; pregunta abierta).

## Verificación de los casos numéricos
Las tablas de `spec.md` se comprobaron con estos dos scripts (solo enteros). Quien cambie un caso debe volver a correrlos. El primero cubre la aritmética de reparto, libro y corte; el segundo es un modelo mínimo del libro con la regla de vigencia, para los casos con reversos (L10, L13, L16 a L18, T1 a T6).

```python
def repartir(T, A, D, modo, valor, tope=None):
    assert 0 < A <= T and D >= 0
    D_ef = min(D, A)
    base = A - D_ef
    if modo == "monto":
        assert 0 <= valor <= base
        C = valor
    else:  # puntos base
        C = (base * valor + 5000) // 10000
        if tope is not None:
            C = min(C, tope)
    aseg, nc = A - D_ef - C, T - A
    pac = D_ef + C + nc
    assert aseg + pac == T and min(aseg, pac, C, nc) >= 0
    return D_ef, base, C, aseg, nc, pac

assert repartir(4500000, 4500000, 1500000, "pb", 1000) == (1500000, 3000000, 300000, 2700000, 0, 1800000)       # R1
assert repartir(3333333, 3333333, 1000001, "pb", 1000) == (1000001, 2333332, 233333, 2099999, 0, 1233334)       # R2
assert repartir(2000005, 2000005, 0, "pb", 1000) == (0, 2000005, 200001, 1800004, 0, 200001)                    # R3
assert repartir(10000000, 10000000, 2000000, "pb", 1000, 500000) == (2000000, 8000000, 500000, 7500000, 0, 2500000)  # R4
assert repartir(4500000, 4000000, 1500000, "monto", 250000) == (1500000, 2500000, 250000, 2250000, 500000, 2250000)  # R5
assert repartir(1200000, 1000000, 1500000, "pb", 1000) == (1000000, 0, 0, 0, 200000, 1200000)                   # R6
assert repartir(4500000, 4500000, 0, "monto", 0) == (0, 4500000, 0, 4500000, 0, 0)                              # R7
assert repartir(1234567, 1234567, 234568, "pb", 2000) == (234568, 999999, 200000, 799999, 0, 434568)            # R8
assert repartir(2000004, 2000004, 0, "pb", 1000) == (0, 2000004, 200000, 1800004, 0, 200000)                    # R9
assert repartir(5000000, 4500000, 1500000, "pb", 1000) == (1500000, 3000000, 300000, 2700000, 500000, 2300000)  # T6
assert 2300000 - 500000 == 1800000                                                # T6: saldo del paciente tras el anticipo
assert (2 * 35000 + 80000, 2 * 35000 - 50000, 150000 - 50000) == (150000, 20000, 100000)                        # L3
assert [1200000 - 400000 * n for n in (1, 2, 3)] == [800000, 400000, 0]                                         # L4
assert (120000 - 100000, 1200000 - 500000) == (20000, 700000)                                                   # L5, L6
assert (500000 - 80000, 500000 - 80000 - 300000, 300000 - 100000) == (420000, 120000, 200000)                   # L7, L8
assert (1000000 - 333334, 1000000 - 333334 - 333333, 1000000 - 333334 - 2 * 333333) == (666666, 333333, 0)      # L9
assert (80000 + 35000, 80000 + 35000 - 35000) == (115000, 80000)                                                # L13
assert (115000 - 80000, 160000 - 80000 - 80000, 80000 + 80000) == (35000, 0, 160000)                            # L16, L19, L18
assert (4500000 - 2700000, 4500000 - 2700000 - 1800000) == (1800000, 0)                                         # T3, T5
assert 200000 + 80000 + 80000 - 80000 == 280000 and 2700000 + 1800000 == 4500000                                # día D
assert 80000 + 80000 - 80000 + 150000 + 4500000 == 4730000                                                      # día D sin fondo
assert (275000 - 280000, 281000 - 280000, 4400000 - 4500000) == (-5000, 1000, -100000)                          # C2, C3
assert (100000 + 80000, 100000 - 80000 + 35000) == (180000, 55000)                                              # C4
print("casos numéricos OK")
```

```python
# Modelo mínimo del libro (solo enteros) para comprobar los casos con reversos.
class Rechazo(Exception):
    pass

class Libro:
    def __init__(self, solo_vigentes=True):
        self.lineas, self.pagos, self.apps = [], [], []   # filas de solo agregar
        self.solo_vigentes = solo_vigentes                # False reproduce el defecto del rechazo de e8aaf0c

    def _vigente(self, filas, i):
        return filas[i]["revierte"] is None and all(f["revierte"] != i for f in filas)

    def aplicado(self, linea=None, pago=None):
        return sum(a["monto"] for a in self.apps
                   if (linea is None or a["linea"] == linea) and (pago is None or a["pago"] == pago))

    def saldo_linea(self, i):
        if self.solo_vigentes and not self._vigente(self.lineas, i):
            return 0                                      # una línea revertida y su reverso suman 0
        return self.lineas[i]["importe"] - self.aplicado(linea=i)

    def sin_aplicar(self, p):
        if self.solo_vigentes and not self._vigente(self.pagos, p):
            return 0                                      # un pago revertido y su reverso suman 0
        return self.pagos[p]["monto"] - self.aplicado(pago=p)

    def saldo(self, responsable=None):                    # suma simple, sin filtros
        ids = [i for i, l in enumerate(self.lineas) if responsable in (None, l["responsable"])]
        return sum(self.lineas[i]["importe"] for i in ids) - sum(self.aplicado(linea=i) for i in ids)

    def a_favor(self, pagador="paciente"):                # suma simple, sin filtros
        ids = [p for p, x in enumerate(self.pagos) if x["pagador"] == pagador]
        return sum(self.pagos[p]["monto"] for p in ids) - sum(self.aplicado(pago=p) for p in ids)

    def _aplicar(self, p, i, monto):
        ok = (0 < monto <= self.saldo_linea(i) and monto <= self.sin_aplicar(p)
              and self.pagos[p]["pagador"] == self.lineas[i]["responsable"])
        if self.solo_vigentes:
            ok = ok and self._vigente(self.lineas, i) and self._vigente(self.pagos, p)
        if not ok:
            raise Rechazo(422)
        self.apps.append(dict(pago=p, linea=i, monto=monto))

    def _auto(self, p):                                   # P3 y N2: líneas con saldo, de la más antigua a la más nueva
        for i, l in enumerate(self.lineas):
            m = min(self.saldo_linea(i), self.sin_aplicar(p))
            if m > 0 and l["responsable"] == self.pagos[p]["pagador"]:
                self._aplicar(p, i, m)

    def linea(self, importe, responsable="paciente"):
        self.lineas.append(dict(importe=importe, responsable=responsable, revierte=None))
        for p, x in enumerate(self.pagos):                # N2: anticipos del paciente, del más antiguo al más nuevo
            if x["pagador"] == "paciente" and x["monto"] > 0:
                self._auto(p)
        return len(self.lineas) - 1

    def pago(self, monto, pagador="paciente", destino=None):
        self.pagos.append(dict(monto=monto, pagador=pagador, revierte=None))
        p = len(self.pagos) - 1
        try:
            if destino is None:
                self._auto(p)
            else:
                for i, m in destino:
                    self._aplicar(p, i, m)
        except Rechazo:                                   # la transacción se deshace completa
            self.pagos.pop()
            self.apps = [a for a in self.apps if a["pago"] != p]
            raise
        return p

    def aplicar(self, p, i, monto):                       # POST /api/pagos/{id}/aplicaciones
        self._aplicar(p, i, monto)

    def revertir_linea(self, i):
        if not self._vigente(self.lineas, i) or self.aplicado(linea=i) != 0:
            raise Rechazo(409)
        l = self.lineas[i]
        self.lineas.append(dict(importe=-l["importe"], responsable=l["responsable"], revierte=i))

    def liberar(self, i):                                 # revierte las aplicaciones vigentes de una línea
        for a in list(self.apps):
            if a["linea"] == i and a["monto"] > 0:
                self.apps.append(dict(pago=a["pago"], linea=i, monto=-a["monto"]))

    def revertir_pago(self, p):
        if not self._vigente(self.pagos, p):
            raise Rechazo(409)
        for a in list(self.apps):
            if a["pago"] == p:
                self.apps.append(dict(pago=p, linea=a["linea"], monto=-a["monto"]))
        x = self.pagos[p]
        self.pagos.append(dict(monto=-x["monto"], pagador=x["pagador"], revierte=p))

    def reparto(self, lineas_viejas, componentes):        # F5
        for i in lineas_viejas:
            self.liberar(i)
            self.revertir_linea(i)
        return [self.linea(m, r) for m, r in componentes]

def rechaza(f, *a, **k):
    try:
        f(*a, **k)
    except Rechazo as e:
        return e.args[0]
    return None

# L10 y L18: un pago revertido no deja saldo a favor ni paga otra línea
b = Libro(); l1 = b.linea(80000); p1 = b.pago(80000); b.revertir_pago(p1)
assert (b.saldo(), b.a_favor(), [x["monto"] for x in b.pagos]) == (80000, 0, [80000, -80000])          # L10
assert (b.sin_aplicar(p1), b.sin_aplicar(p1 + 1)) == (0, 0)                                             # L18
l2 = b.linea(80000)
assert (b.saldo_linea(l2), b.saldo(), b.a_favor()) == (80000, 160000, 0)                                # L18: N2 no lo usa
assert rechaza(b.aplicar, p1, l2, 80000) == 422 and rechaza(b.aplicar, p1 + 1, l2, 80000) == 422        # L18
assert rechaza(b.revertir_pago, p1) == 409                                                              # B8

# L13, L16 y L17: una línea revertida y su reverso no reciben pagos
b = Libro(); a1 = b.linea(80000); a2 = b.linea(35000); b.revertir_linea(a2); rev = a2 + 1
assert (b.saldo(), [b.saldo_linea(i) for i in (a1, a2, rev)]) == (80000, [80000, 0, 0])                 # L13
assert rechaza(b.pago, 35000, destino=[(a2, 35000)]) == 422 and len(b.pagos) == 0                       # L17
assert rechaza(b.pago, 35000, destino=[(rev, 35000)]) == 422 and b.saldo() == 80000                     # L17
p = b.pago(115000)
assert (b.aplicado(linea=a1), b.aplicado(linea=a2), b.aplicado(linea=rev)) == (80000, 0, 0)             # L16
assert (b.saldo(), b.a_favor(), b.sin_aplicar(p)) == (0, 35000, 35000)                                  # L16

# T1 a T5: el depósito de la aseguradora cae en la línea nueva, no en la original revertida
b = Libro(); orig = b.linea(4500000, "aseguradora")
ase, ded, coa = b.reparto([orig], [(2700000, "aseguradora"), (1500000, "paciente"), (300000, "paciente")])
todas = (orig, orig + 1, ase, ded, coa)
assert [b.saldo_linea(i) for i in todas] == [0, 0, 2700000, 1500000, 300000]                            # T1
assert (b.saldo(), b.saldo("aseguradora"), b.saldo("paciente")) == (4500000, 2700000, 1800000)          # T1, T2
b.pago(2700000, "aseguradora")
assert [b.saldo_linea(i) for i in todas] == [0, 0, 0, 1500000, 300000]                                  # T3
assert (b.aplicado(linea=orig), b.aplicado(linea=ase)) == (0, 2700000)                                  # T3
assert (b.saldo("aseguradora"), b.saldo("paciente"), b.saldo()) == (0, 1800000, 1800000)                # T3
assert rechaza(b.pago, 1800000, "aseguradora", destino=[(ded, 1500000), (coa, 300000)]) == 422          # T4
assert rechaza(b.pago, 2700000, "aseguradora", destino=[(orig, 2700000)]) == 422                        # T3: no se cobra dos veces
assert (b.saldo(), b.a_favor("aseguradora")) == (1800000, 0)                                            # T4
b.pago(1800000)
assert ([b.saldo_linea(i) for i in todas], b.saldo(), b.a_favor()) == ([0, 0, 0, 0, 0], 0, 0)           # T5

# T6: el anticipo liberado por el reparto vuelve a aplicarse; el pago original no cambia
b = Libro(); ant = b.pago(500000); o1 = b.linea(4500000, "aseguradora"); o2 = b.linea(500000)
assert (b.saldo("paciente"), b.a_favor()) == (0, 0)
ase, ded, coa, noc = b.reparto([o1, o2], [(2700000, "aseguradora"), (1500000, "paciente"),
                                          (300000, "paciente"), (500000, "paciente")])
assert [b.saldo_linea(i) for i in (ase, ded, coa, noc)] == [2700000, 1000000, 300000, 500000]           # T6
assert (b.saldo("paciente"), b.a_favor(), len(b.pagos), b.pagos[ant]["monto"]) == (1800000, 0, 1, 500000)  # T6

# El defecto señalado en la revisión de e8aaf0c, reproducido sin la regla de vigencia
m = Libro(solo_vigentes=False); x1 = m.linea(80000); x2 = m.linea(35000); m.revertir_linea(x2); m.pago(115000)
assert (m.aplicado(linea=x2), m.saldo(), m.a_favor()) == (35000, -35000, 0)
m = Libro(solo_vigentes=False); o = m.linea(4500000, "aseguradora")
n = m.reparto([o], [(2700000, "aseguradora"), (1500000, "paciente"), (300000, "paciente")]); m.pago(2700000, "aseguradora")
assert (m.aplicado(linea=o), m.saldo_linea(n[0])) == (2700000, 2700000)
m = Libro(solo_vigentes=False); y = m.linea(80000); q = m.pago(80000); m.revertir_pago(q)
assert m.sin_aplicar(q) == 80000
print("casos del libro con reversos OK")
```

## Observability
- Logs estructurados con `request_id`, `usuario_id`, `consultorio_id` e ids de cargo, pago, corte o trámite. Nunca montos ligados a un paciente, conceptos, referencias, nombres ni el cuerpo de la petición.
- Métricas: pagos registrados, reversos, 409 por duplicado y por llave, 409 por corte cerrado, cortes cerrados con diferencia distinta de 0, transiciones rechazadas, latencia de `POST /api/pagos` y `GET /api/caja/corte`.
- Comprobación periódica (y test): para cada corte cerrado, el esperado guardado es igual al recalculado; ninguna línea con saldo negativo; ningún saldo a favor negativo; ninguna línea revertida, reverso de línea, pago revertido o reverso de pago con aplicaciones que no sumen 0. Si falla, alerta: es un defecto, no un dato a corregir a mano.
- Alertas: pico de reversos o de duplicados rechazados; trámites detenidos (E8) como pendientes dentro de la app.

## Rollout and rollback
- Detrás de la bandera `cobros` hasta que QRX-022 y QRX-023 pasen el caso de referencia de punta a punta en staging con datos ficticios.
- Antes del primer dato real: `/uak-secure` y `security-reviewer` sin hallazgos HIGH, y respuesta humana a las preguntas abiertas que cambian aritmética (base del coaseguro, quién cobra el deducible).
- Rollback: apagar la bandera y volver a la imagen anterior. Sin datos reales se puede hacer `alembic downgrade`. Con datos reales, el libro nunca se borra ni se reescribe: los errores se corrigen con reversos y las migraciones solo avanzan.

## Cost
Sin proveedor externo ni llamadas a IA: todo vive en el mismo PostgreSQL. Volumen esperado en el piloto: decenas de pagos al día, así que las sumas derivadas no necesitan caché. Costo por 1000 usuarios: no estimado.

## Tasks
Ya están en `.uak/TASKS.md`; esta spec no agrega tareas.
- QRX-007: tablas, restricciones y permisos de base de «Data and migrations»; payload de `pago.registrado`.
- QRX-021: estados, historial, `repartir` y alertas (criterios E y F1 a F4, F8; casos R y T2).
- QRX-022: libro, pagos, duplicados, anticipos, parcialidades, aplicar reparto y rechazo en día cerrado (criterios B, P, N, Q, D, K6, F5 a F7, X; casos L y T), incluida la regla de vigencia (B10, N4).
- QRX-023: apertura y corte (criterios K salvo K6; casos C).
- QRX-029: usa los totales del cargo.

Cada tarea empieza por los tests con los nombres de `spec.md` en rojo. Los nombres sin `*` son propuestos: se agregan al `Tests:` de cada tarea por PR al backlog.
