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
