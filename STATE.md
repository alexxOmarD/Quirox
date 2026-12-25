# STATE

Phase: execution
Updated: 1798237088
AVAILABLE: (25; last 12) ... QRX-021 QRX-022 QRX-023 QRX-024 QRX-025 QRX-026 QRX-027 QRX-028 QRX-029 QRX-030 QRX-031 QRX-032 
CLAIMED: QRX-006 
BLOCKED: -
REVIEW: QRX-005 QRX-007 
INTEGRATED: QRX-001 QRX-002 QRX-003 QRX-004 QRX-033 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-005 | REVIEW | cris-1 | until 1798323473
QRX-006 | CLAIMED | cris-4 | until 1798251488
QRX-007 | REVIEW | cris-3 | until 1798322353

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1797882334 | QRX-007 | RLS y permisos en la migración; funciones previas a la sesión quedan para QRX-009 | Why: sus firmas las define el login
- 1797901064 | QRX-033 | recorded INTEGRATED without a review by alexis | Why: PR 8 mezclado por una persona; aprobado antes por otro agente en claims
- 1798234919 | deadline abandoned/QRX-007.rejected/1798234843 | ABANDONED | QRX-007 abandoned: owner alexis-2 not seen for 4678 min; Claim kept, nothing released.
- 1798235953 | QRX-007 | renglones de receta y corte solo en la transacción de su encabezado (now()) | Why: la app no puede escribir emitida_en ni cerrado_en; sobrevive savepoints
- 1798236048 | QRX-005 | Opus 5.6 u Opus 5.5 según retención; transcriptor sin elegir; D6 aproximada 0.7 provisional | Why: 0 inventados en 20 notas; Whisper en CPU tarda 33 s co

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
