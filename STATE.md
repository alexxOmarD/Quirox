# STATE

Phase: execution
Updated: 1797831964
AVAILABLE: (27; last 12) ... QRX-020 QRX-021 QRX-022 QRX-023 QRX-024 QRX-025 QRX-026 QRX-027 QRX-028 QRX-029 QRX-030 QRX-031 
CLAIMED: QRX-001 QRX-004 
BLOCKED: -
REVIEW: QRX-002 QRX-003 
INTEGRATED: -
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-001 | CLAIMED | alexis-1 | until 1797845913
QRX-002 | REVIEW | alexis-2 | until 1797918134
QRX-003 | REVIEW | cris-1 | until 1797918357
QRX-004 | CLAIMED | cris-2 | until 1797846364

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797831846 | QRX-003 | IA solo propone; propuesta separada de la nota; escaneo separado del estado por revisar; legal no verificado va a Open questions | Why: principios 4, 6 y 7
- 1797831895 | QRX-004 | reversos con signo contrario; saldo derivado; reparto con coaseguro monto o pb y redondeo (base*pb+5000)//10000; duplicado por paciente+forma+referencia | 
- 1797831927 | QRX-003 | entrega de archivos por servicio propio con URL HMAC en origen aparte; ningun proveedor elegido hasta spikes; propuesta de IA separada del expediente | Why
- 1797831957 | QRX-003 | sin cambios | Why: -
- 1797831964 | QRX-004 | servicios libro/caja/tramites no se importan, se comunican por tablas de QRX-007; candados consultivos; corte como acta | Why: QRX-021 y QRX-022 corren en 

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
