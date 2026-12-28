# worklog/WL-1798441221-alexis-4-QRX-020-hack.61J4zw.md · QRX-020

## Live summary
- Done: propuesta de constancia y póliza, aceptación y bitácora; suite completa rc=0
- Decision: lector PDF pendiente (SinLector); permiso constancia = factura editar (matriz no tiene PerfilFiscal)
- Why: pyproject sin lector PDF; permisos.md lista PerfilFiscal/Factura
- Failing: NameError y KeyError en rojo antes de la aserción; ya corregidos
- Commands: uv run pytest -q; uv run ruff check
- Next: frontend web/src/features/extraccion y cableado

## History
- 1798441221 | CLAIMED | alexis-4 | claim; next: escribir el validador de RFC y su test; lessons shown #5 | Harness: unknown | Model: unknown
- 1798441392 | CLAIMED | alexis-4 | checkpoint; next: tests de propuesta: aceptación y bitácora (rojos antes de implementar) | Harness: unknown | Model: unknown
- 1798441715 | CLAIMED | alexis-4 | checkpoint; next: frontend web/src/features/extraccion y cableado | Harness: unknown | Model: unknown
- 1798441778 | CLAIMED | alexis-4 | Paths extended: +web/src/features/documentos/index.tsx · why: la propuesta vive junto al documento: el panel se monta en el detalle de documentos (QRX-019) | Harness: unknown | Model: unknown
