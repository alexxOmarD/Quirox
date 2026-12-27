# STATE

Phase: execution
Updated: 1798335364
AVAILABLE: (18; last 12) ... QRX-019 QRX-020 QRX-021 QRX-022 QRX-023 QRX-024 QRX-025 QRX-026 QRX-027 QRX-028 QRX-029 QRX-031 
CLAIMED: QRX-012 QRX-030 QRX-032 QRX-037 
BLOCKED: -
REVIEW: QRX-008 QRX-010 QRX-011 
INTEGRATED: QRX-001 QRX-002 QRX-003 QRX-004 QRX-005 QRX-006 QRX-007 QRX-009 QRX-033 QRX-034 QRX-035 QRX-036 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-008 | REVIEW | alexis-2 | until 1798351127
QRX-010 | REVIEW | alexis-2 | until 1798345818
QRX-011 | REVIEW | alexis-1 | until 1798344489
QRX-012 | CLAIMED | alexis-4 | until 1798349764
QRX-030 | CLAIMED | alexis-3 | until 1798280626 (EXPIRED: release --expired --read-summary TOKEN)
QRX-032 | CLAIMED | alexis-2 | until 1798271393 (EXPIRED: release --expired --read-summary TOKEN)
QRX-037 | CLAIMED | cris-9 | until 1798348236

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798316730 | deadline lease/QRX-030/1798280626 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798316730 | deadline lease/QRX-032/1798271393 | REQUIRES_RECOVERY | Claim kept; read the summary and use release --expired --read-summary. No work is deleted.
- 1798316730 | deadline abandoned/QRX-032.lease/1798271393 | ABANDONED | QRX-032 abandoned: lease expired 755 min ago; Claim kept, nothing released.
- 1798316730 | deadline abandoned/QRX-030.lease/1798280626 | ABANDONED | QRX-030 abandoned: lease expired 601 min ago; Claim kept, nothing released.
- 1798333985 | allow | crisMmolina | test change: QRX-037 | Why: La semilla ahora pide confirmar la base; se adapta semilla_usa_la_cuenta_duena

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
