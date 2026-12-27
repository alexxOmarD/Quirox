# STATE

Phase: execution
Updated: 1798342556
AVAILABLE: (18; last 12) ... QRX-019 QRX-020 QRX-021 QRX-022 QRX-023 QRX-024 QRX-025 QRX-026 QRX-027 QRX-028 QRX-029 QRX-031 
CLAIMED: -
BLOCKED: -
REVIEW: QRX-032 QRX-037 
INTEGRATED: (17; last 12) ... QRX-006 QRX-007 QRX-008 QRX-009 QRX-010 QRX-011 QRX-012 QRX-030 QRX-033 QRX-034 QRX-035 QRX-036 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-032 | REVIEW | alexis-2 | until 1798427733
QRX-037 | REVIEW | cris-9 | until 1798424990

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798316730 | deadline lease/QRX-032/1798271393 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798316730 | deadline abandoned/QRX-032.lease/1798271393 | ABANDONED | QRX-032 abandoned: lease expired 755 min ago; Claim kept, nothing released.
- 1798316730 | deadline abandoned/QRX-030.lease/1798280626 | ABANDONED | QRX-030 abandoned: lease expired 601 min ago; Claim kept, nothing released.
- 1798333985 | allow | crisMmolina | test change: QRX-037 | Why: La semilla ahora pide confirmar la base; se adapta semilla_usa_la_cuenta_duena
- 1798340716 | QRX-032 | la feature exporta publica(hash) para que App.tsx muestre #/invitacion/<token> sin barra | Why: quien acepta aún no tiene cuenta

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
