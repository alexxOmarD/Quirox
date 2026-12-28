# STATE

Phase: execution
Updated: 1798487352
AVAILABLE: QRX-025 QRX-029 QRX-031 QRX-028 
CLAIMED: QRX-021 QRX-024 
BLOCKED: -
REVIEW: QRX-038 
INTEGRATED: (36; last 12) ... QRX-030 QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 QRX-043 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-021 | CLAIMED | alexis-5 | until 1798501353
QRX-024 | CLAIMED | alexis-6 | until 1798501157
QRX-038 | REVIEW | cris-11 | until 1798516829

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798480519 | deadline abandoned/QRX-020.lease/1798456307 | ABANDONED | QRX-020 abandoned: lease expired 403 min ago; Claim kept, nothing released.
- 1798480639 | extend QRX-043 | cris-19 | +web/src/lib/realtime.ts#conectarTiempoReal | Why: al volver a entrar, la conexión en vivo debe reanudarse sin recargar
- 1798485367 | deadline decision/QRX-020-1798484369/1798485269 | BLOCKED_OTHER_TASK | Option: Lector de PDF pendiente de decisión humana: sin lector, la extracción cae en captura
- 1798486378 | QRX-020 | none | Why: merge humano
- 1798486953 | QRX-021 | persistencia sobre libro existente (aplicar reparto = QRX-022); marcas de checklist informe/solicitud van en historial datos | Why: informe y solicitud no 

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
