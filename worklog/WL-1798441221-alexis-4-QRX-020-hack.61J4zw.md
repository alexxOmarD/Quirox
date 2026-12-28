# worklog/WL-1798441221-alexis-4-QRX-020-hack.61J4zw.md · QRX-020

## Live summary
- Done: validador RFC (E4) y parser de constancia con tests verdes; commits e57c0e9, b110a98
- Decision: parser sin lector PDF: texto ya extraído; sin librería nueva
- Why: SECURITY.md: dependencia requiere decisión
- Failing: red inicial: NameError por nombre de función, luego aserción
- Commands: uv run pytest -q app/tests/test_extraccion.py
- Next: tests de propuesta: aceptación y bitácora (rojos antes de implementar)

## History
- 1798441221 | CLAIMED | alexis-4 | claim; next: escribir el validador de RFC y su test; lessons shown #5 | Harness: unknown | Model: unknown
- 1798441392 | CLAIMED | alexis-4 | checkpoint; next: tests de propuesta: aceptación y bitácora (rojos antes de implementar) | Harness: unknown | Model: unknown
