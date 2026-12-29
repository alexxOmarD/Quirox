# STATE

Phase: execution
Updated: 1798528821
AVAILABLE: -
CLAIMED: QRX-025 
BLOCKED: QRX-028 
REVIEW: QRX-024 QRX-031 QRX-038 QRX-045 QRX-046 
INTEGRATED: (39; last 12) ... QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 QRX-043 QRX-044 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-024 | REVIEW | alexis-6 | until 1798599630
QRX-025 | CLAIMED | alexis-11 | until 1798528659 (EXPIRED: release --expired --read-summary TOKEN)
QRX-028 | BLOCKED | alexis-7 | until 1798530723
QRX-031 | REVIEW | alexis-12 | until 1798601076
QRX-038 | REVIEW | cris-11 | until 1798516829
QRX-045 | REVIEW | cris-22 | until 1798615033
QRX-046 | REVIEW | alexis-10 | until 1798600924

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798511516 | deadline lease/QRX-028/1798511399 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798511516 | deadline abandoned/QRX-028.lease/1798511399 | ABANDONED | QRX-028 abandoned: lease expired 1 min ago; Claim kept, nothing released.
- 1798512074 | extend QRX-024 | alexis-6 | +web/src/features/ficha/Historia.tsx | Why: montar el bot√≥n de descarga del historial; autorizado por el usuario en el chat del lead (S√
- 1798514112 | QRX-025 | escaneo simulado en BD de pruebas (ADR 0004 pendiente); extraccion manual sin IA | Why: EscanerPendiente deja todo en pendiente; sin proveedor IA no hay pr
- 1798514259 | QRX-025 | no marcar done: smoke falla por lint de QRX-029 en main; CI pendiente de ci.yml; PR depende de #54 | Why: smoke debe pasar antes de done y no es de mis Pat

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
