# STATE

Phase: execution
Updated: 1798433043
AVAILABLE: QRX-020 QRX-021 QRX-022 QRX-023 QRX-024 QRX-025 QRX-026 QRX-027 QRX-028 QRX-029 QRX-031 QRX-040 
CLAIMED: QRX-017 
BLOCKED: -
REVIEW: QRX-038 QRX-039 
INTEGRATED: (25; last 12) ... QRX-014 QRX-015 QRX-016 QRX-018 QRX-019 QRX-030 QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-017 | CLAIMED | alexis-1 | until 1798436617
QRX-038 | REVIEW | cris-11 | until 1798516829
QRX-039 | REVIEW | cris-12 | until 1798518390

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798417018 | extend QRX-016 | alexis-1 | +web/src/features/consulta/index.tsx | Why: el editor se reinicia con la nota que devuelve aceptar la propuesta (key por versión)
- 1798417391 | QRX-016 | Fakes only; sin proveedor real (SinProveedor falla -> captura manual); D6 literal, negaciones sin cubrir; reintento manual, sin reintento automático | Why
- 1798422217 | QRX-017 | emitir sobre borrador o firmada de consulta propia; vista previa JSON (X-Frame-Options DENY); inserta con Core por los GRANT; folio REC-NNNNNN | Why: grant
- 1798422264 | extend QRX-017 | alexis-1 | +web/src/features/consulta/Editor.tsx | Why: el botón de receta vive en la nota (QRX-015, ya integrada)
- 1798422268 | extend QRX-017 | alexis-1 | +web/src/features/consulta/Lectura.tsx | Why: la receta también se emite desde la nota firmada

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
