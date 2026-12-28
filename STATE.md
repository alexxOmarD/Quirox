# STATE

Phase: execution
Updated: 1798442125
AVAILABLE: QRX-021 QRX-024 QRX-025 QRX-027 QRX-028 QRX-029 QRX-031 
CLAIMED: QRX-020 QRX-026 
BLOCKED: -
REVIEW: QRX-017 QRX-038 
INTEGRATED: (31; last 12) ... QRX-023 QRX-030 QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-017 | REVIEW | alexis-1 | until 1798528525
QRX-020 | CLAIMED | alexis-4 | until 1798456307
QRX-026 | CLAIMED | cris-18 | until 1798456205
QRX-038 | REVIEW | cris-11 | until 1798516829

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798441778 | extend QRX-020 | alexis-4 | +web/src/features/documentos/index.tsx | Why: la propuesta vive junto al documento: el panel se monta en el detalle de documentos (QRX-01
- 1798441907 | QRX-020 | PR abierto antes de done: falta capturas UI y design-critic | Why: done exige .uak-shots y critic SHIP en web/
- 1798441943 | extend QRX-026 | cris-18 | +app/services/citas.py#crear | Why: la ficha dice quién capturó la cita y hoy no se registra
- 1798441947 | extend QRX-026 | cris-18 | +app/routers/citas.py#crear | Why: pasar quién crea la cita a la bitácora
- 1798441965 | extend QRX-026 | cris-18 | +app/services/documentos.py#subir_del_consultorio | Why: la ficha dice quién subió el documento y hoy no se registra

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
