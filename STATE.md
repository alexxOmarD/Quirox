# STATE

Phase: execution
Updated: 1798594212
AVAILABLE: -
CLAIMED: QRX-028 
BLOCKED: -
REVIEW: QRX-025 
INTEGRATED: (48; last 12) ... QRX-039 QRX-040 QRX-041 QRX-042 QRX-043 QRX-044 QRX-045 QRX-046 QRX-047 QRX-048 QRX-049 QRX-050 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-025 | REVIEW | alexis-11 | until 1798662477
QRX-028 | CLAIMED | alexis-7 | until 1798590881 (EXPIRED: release --expired --read-summary TOKEN)

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798531531 | deadline lease/QRX-028/1798530723 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798531531 | deadline abandoned/QRX-028.lease/1798530723 | ABANDONED | QRX-028 abandoned: lease expired 13 min ago; Claim kept, nothing released.
- 1798594116 | extend QRX-028 | alexis-7 | +web/src/App.tsx | Why: la pantalla pública cabe en max-w-5xl y reduce las capturas a 75 %; la landing necesita el ancho completo sin ba
- 1798594212 | deadline lease/QRX-028/1798590881 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798594212 | deadline abandoned/QRX-028.lease/1798590881 | ABANDONED | QRX-028 abandoned: lease expired 55 min ago; Claim kept, nothing released.

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
