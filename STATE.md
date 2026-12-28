# STATE

Phase: execution
Updated: 1798441805
AVAILABLE: QRX-021 QRX-024 QRX-025 QRX-027 QRX-028 QRX-029 QRX-031 
CLAIMED: QRX-020 QRX-026 
BLOCKED: -
REVIEW: QRX-017 QRX-038 
INTEGRATED: (31; last 12) ... QRX-023 QRX-030 QRX-032 QRX-033 QRX-034 QRX-035 QRX-036 QRX-037 QRX-039 QRX-040 QRX-041 QRX-042 
CANCELLED: -

Claims (first 24; status --task ID shows detail):
QRX-017 | REVIEW | alexis-1 | until 1798527571
QRX-020 | CLAIMED | alexis-4 | until 1798456115
QRX-026 | CLAIMED | cris-18 | until 1798456205
QRX-038 | REVIEW | cris-11 | until 1798516829

Blockers: BLOCKED tasks; use status --task ID --summary.
Current decisions (last 5):
- 1798438778 | deadline abandoned/QRX-017.rejected/1798434167 | ABANDONED | QRX-017 abandoned: owner alexis-1 not seen for 92 min; Claim kept, nothing released.
- 1798438778 | deadline decision/QRX-023-1798437777/1798438677 | REVERSIBLE_AND_LOG | Option: la pantalla de caja usa la receta detail (corte y movimientos al lado), y el cierre ac
- 1798441392 | QRX-020 | parser sin lector PDF: texto ya extraído; sin librería nueva | Why: SECURITY.md: dependencia requiere decisión
- 1798441715 | QRX-020 | lector PDF pendiente (SinLector); permiso constancia = factura editar (matriz no tiene PerfilFiscal) | Why: pyproject sin lector PDF; permisos.md lista Per
- 1798441778 | extend QRX-020 | alexis-4 | +web/src/features/documentos/index.tsx | Why: la propuesta vive junto al documento: el panel se monta en el detalle de documentos (QRX-01

Global next step: available P0; else review PRs, tests, demo, rehearsal.
Why: bounded snapshot to resume without rereading history.
