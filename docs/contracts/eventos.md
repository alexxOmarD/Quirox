# Eventos de tiempo real

Fuente: `app/schemas/eventos.py`. Transporte: QRX-010.

1. Quien produce el evento inserta una fila en `eventos` (`tipo`, `datos`) en la misma transacción que el cambio.
2. El `NOTIFY` lleva solo `{consultorio_id, evento_id}`: `LISTEN/NOTIFY` no respeta RLS.
3. Antes de enviar, el servidor relee la fila bajo RLS con el consultorio del suscriptor.

`datos` lleva **solo ids y banderas**: nunca nombres, montos, texto clínico ni nombres de archivo. El cliente vuelve a pedir el recurso.

| `tipo` | `datos` (además de `evento_id`) | Lo publica |
|---|---|---|
| `solicitud.creada` | `solicitud_id` | QRX-012 |
| `cita.creada` | `cita_id`, `paciente_id` | QRX-014 |
| `cirugia.registrada` | `caso_id`, `paciente_id` | QRX-018 |
| `pendiente.creado` | `pendiente_id` | QRX-018 |
| `documento.recibido` | `documento_id`, `paciente_id` | QRX-019 |
| `pago.registrado` | `pago_id`, `paciente_id`, `es_reverso` | QRX-022 |

## Avisos al teléfono (QRX-027)
Quien publica no hace nada más: al confirmarse la transacción, `app/services/push.py` relee los eventos y avisa.

| `tipo` | A quién |
|---|---|
| `cirugia.registrada` | a cada asistente activa |
| `pendiente.creado` | a la persona en `asignado_a` |

- Nadie recibe aviso de lo que hizo: el autor sale de la línea de `bitacora` de **la misma transacción**. Si una función crea pendientes sin escribirla, quien los crea también recibe el suyo.
- Una persona recibe un solo aviso por transacción.
- El texto es fijo y está en `push.py`. Nunca lleva nombre, diagnóstico, monto ni el texto del pendiente.
