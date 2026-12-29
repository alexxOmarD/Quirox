# STATE

Phase: execution
Updated: 1798511516
AVAILABLE: QRX-025 QRX-031 
CLAIMED: QRX-024 QRX-028 
BLOCKED: -
REVIEW: QRX-021 QRX-029 QRX-038 QRX-045 
INTEGRATED: (37; last 12) ... QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 QRX-043 QRX-044 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-021 | REVIEW | alexis-5 | until 1798581737
QRX-024 | CLAIMED | alexis-6 | until 1798501759 (EXPIRED: release --expired --read-summary TOKEN)
QRX-028 | CLAIMED | alexis-7 | until 1798511399 (EXPIRED: release --expired --read-summary TOKEN)
QRX-029 | REVIEW | alexis-8 | until 1798595759
QRX-038 | REVIEW | cris-11 | until 1798516829
QRX-045 | REVIEW | cris-22 | until 1798579480

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798504863 | deadline abandoned/QRX-024.lease/1798501759 | ABANDONED | QRX-024 abandoned: lease expired 51 min ago; Claim kept, nothing released.
- 1798504863 | deadline decision/QRX-028-1798497184/1798498084 | BLOCKED_OTHER_TASK | Option: Montar la landing en web/src/App.tsx (ruta pública sin barra, #/ por defecto) con una
- 1798505235 | deadline abandoned/QRX-045.rejected/1798505072 | ABANDONED | QRX-045 abandoned: owner cris-22 not seen for 202 min; Claim kept, nothing released.
- 1798511516 | deadline lease/QRX-028/1798511399 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798511516 | deadline abandoned/QRX-028.lease/1798511399 | ABANDONED | QRX-028 abandoned: lease expired 1 min ago; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
