# ADR 0006 · Libro de cargos y pagos: solo agregar, saldo derivado y corrección por reverso

- Status: proposed · Date: 2026-12-20 · Decider: Cristopher

## Context
- `IDEA.md` §5 pide un libro de cargos y pagos con partida doble simplificada: cada pago se aplica a líneas de cargo y el saldo es la suma de cargos menos los pagos aplicados. El corte compara lo esperado por forma de pago con lo contado.
- `PROJECT.md`: dinero siempre en enteros (principio 5); el LLM nunca produce un monto, saldo o corte (principio 4); aislamiento por consultorio (principio 6); cobertura del 100 % en libro, caja y trámites; meta del piloto de 0 diferencias no explicadas en el corte.
- Quien cobra es una persona del consultorio que maneja efectivo. El diseño debe impedir que un monto cambie sin rastro y dejar claro quién cobró (STRIDE en `docs/specs/003-cobros/plan.md`).
- Una vez que haya pagos reales, cambiar la forma del libro obliga a migrar dinero ya registrado: es costoso de revertir.

## Decision
1. **Solo agregar.** `cargos`, `lineas_cargo`, `pagos` y `aplicaciones` nunca se actualizan ni se borran. Se impone en la base: el rol `quirox_app` (ADR 0003) solo tiene `SELECT` e `INSERT` sobre ellas.
2. **Corrección por reverso.** Un error se corrige insertando una fila de la misma tabla con el signo contrario y `revierte_id` apuntando a la original, con motivo y autor. `UNIQUE (revierte_id)` impide revertir dos veces; un reverso no se revierte. Revertir un pago revierte también sus aplicaciones en la misma transacción.
3. **Saldo derivado, nunca guardado.** Saldo = `SUM(cantidad × precio_centavos)` de las líneas − `SUM(monto_centavos)` de las aplicaciones. Saldo a favor = pagos − aplicaciones. Como los reversos ya restan, las sumas agregadas no llevan filtros. No existe columna de saldo en ninguna tabla.
4. **Partida doble simplificada.** No hay catálogo de cuentas. La `aplicación` es el asiento que une un pago con una línea; un pago sin aplicar es un anticipo. **Regla de vigencia:** una fila está vigente si no es un reverso ni ha sido revertida; una fila revertida y su reverso suman 0 y quedan cerradas. Solo una línea vigente recibe aplicaciones y solo un pago vigente se aplica; el saldo por línea y el monto sin aplicar por pago solo existen para filas vigentes. Sin esta regla las sumas agregadas seguirían cuadrando en el total pero un pago podría caer en una línea revertida o un pago revertido podría pagar una línea. Invariantes: 0 ≤ saldo de cada línea vigente ≤ su importe; saldo a favor ≥ 0; el pagador del pago es igual al responsable de la línea.
5. **Enteros en centavos.** `BIGINT` en la base y enteros estrictos en la API. El único redondeo del dominio es el coaseguro por porcentaje (`spec.md` §Reparto).
6. **El día de caja es del pago.** Cada pago y cada reverso llevan `fecha_caja`, puesta por el servidor. Un reverso cae en el día en que se hace, no en el del pago original.
7. **El corte es un acta.** Al cerrar se inserta una fila con esperado, contado y diferencia por forma. No se permite ningún pago en un día cerrado, así que recalcular el esperado desde el libro da siempre el valor del acta; un test y una comprobación periódica lo verifican.
8. **Sin duplicados.** `Idempotency-Key` obligatoria con índice único, más detección por paciente, forma y referencia normalizada. Las escrituras de un mismo paciente se serializan con un candado consultivo de transacción.

## Alternatives
- **Filas editables con saldo guardado en el cargo:** más simple de leer, pero el saldo puede divergir de sus movimientos, un `UPDATE` borra el rastro de quién cambió qué y un corte ya cerrado cambiaría al editar un pago viejo.
- **Marcar filas como anuladas (`anulado_en`):** exige `UPDATE` sobre el libro, cada suma debe recordar el filtro, y la anulación de un pago de ayer cambiaría el corte de ayer.
- **Contabilidad de partida doble completa (cuentas, pólizas, debe y haber):** correcta, pero el consultorio no lleva contabilidad aquí; agrega conceptos que la asistente no usa y `IDEA.md` pide la versión simplificada.
- **Event sourcing con proyecciones:** da el mismo rastro, pero suma infraestructura (reconstrucción, versionado de eventos) que el volumen del piloto no justifica. Las tablas de solo agregar ya son el registro de eventos.
- **`NUMERIC` o decimales en pesos:** evita el error binario, pero permite fracciones de centavo y contradice el principio 5; los enteros hacen imposible el caso.
- **Cadena de hashes por fila para evidenciar manipulación:** protege contra quien tenga el rol dueño de la base. Se pospone: complica las inserciones concurrentes, y hoy ese rol no lo usa la aplicación y hay respaldos. Se puede agregar después sin cambiar las filas existentes.

## Consequences
- **Fácil:** auditar (cada fila tiene autor y fecha y nunca cambia); cuadrar la caja (un corte cerrado no puede moverse); probar (el saldo es una suma; los casos numéricos de la spec son aserciones directas); razonar sobre concurrencia (solo inserciones bajo un candado por paciente).
- **Difícil:** la regla de vigencia no es una restricción declarativa de la base (depende de que exista o no otra fila): la impone el servicio bajo el candado del paciente y la vigila una comprobación periódica. No hay «editar pago»: la interfaz debe ofrecer «revertir y volver a capturar» y mostrar los reversos sin confundir. Cada saldo cuesta una suma; con el volumen de un consultorio basta con índices, y si creciera se agrega una vista materializada sin cambiar el libro. Las tablas crecen siempre. Cambiar el responsable de una línea o aplicar el reparto de la aseguradora implica revertir y volver a crear líneas.
- **Datos personales:** el libro guarda ids, no nombres, pero `concepto`, `descripcion_interna` y `referencia` pueden contener datos sensibles y no se pueden borrar desde la aplicación. Si una solicitud de cancelación de datos lo exigiera, se haría con una migración revisada que anonimice esos textos sin tocar montos. Cómo aplica la LFPDPPP a registros de cobro está **sin verificar**.
- **Cómo revertir esta decisión:** las tablas de solo agregar contienen toda la historia, así que se puede migrar a un modelo con saldos guardados o a partida doble completa derivando el estado desde ellas. Lo contrario (recuperar historia desde saldos guardados) no es posible; por eso se elige este lado.
