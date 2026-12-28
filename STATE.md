# STATE

Phase: execution
Updated: 1798486428
AVAILABLE: QRX-024 QRX-025 QRX-029 QRX-031 QRX-028 
CLAIMED: QRX-021 
BLOCKED: -
REVIEW: QRX-027 QRX-038 
INTEGRATED: (35; last 12) ... QRX-030 QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 QRX-043 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-021 | CLAIMED | alexis-5 | until 1798500828
QRX-027 | REVIEW | cris-20 | until 1798572274
QRX-038 | REVIEW | cris-11 | until 1798516829

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798480519 | deadline lease/QRX-020/1798456307 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798480519 | deadline abandoned/QRX-020.lease/1798456307 | ABANDONED | QRX-020 abandoned: lease expired 403 min ago; Claim kept, nothing released.
- 1798480639 | extend QRX-043 | cris-19 | +web/src/lib/realtime.ts#conectarTiempoReal | Why: al volver a entrar, la conexión en vivo debe reanudarse sin recargar
- 1798485367 | deadline decision/QRX-020-1798484369/1798485269 | BLOCKED_OTHER_TASK | Option: Lector de PDF pendiente de decisión humana: sin lector, la extracción cae en captura
- 1798486378 | QRX-020 | none | Why: merge humano

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
