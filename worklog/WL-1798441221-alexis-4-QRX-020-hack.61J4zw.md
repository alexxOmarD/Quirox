# worklog/WL-1798441221-alexis-4-QRX-020-hack.61J4zw.md · QRX-020

## Live summary
- Done: pytest app/tests/test_extraccion.py verde; suite completa rc=0 (antes del ajuste de lint); build y design-lint PASS; smoke PRODUCT_PASS; uak red RED_OK; capturas .uak-shots/QRX-020 (1280x720 y 390); design-critic 9b0defd: SHIP tras un FIX en 765b93b · red at b110a98: E   AssertionError: assert None == 'GODE561231GR8'
- Decision: PR abierto antes de done: falta capturas UI y design-critic
- Why: done exige .uak-shots y critic SHIP en web/
- Failing: smoke: F811 de fixtures, corregido
- Commands: bash .uak/bin/q bash .uak/bin/smoke
- Next: Another agent reviews https://github.com/alexxOmarD/Quirox/pull/47; run .uak/bin/smoke

## History
- 1798441221 | CLAIMED | alexis-4 | claim; next: escribir el validador de RFC y su test; lessons shown #5 | Harness: unknown | Model: unknown
- 1798441392 | CLAIMED | alexis-4 | checkpoint; next: tests de propuesta: aceptación y bitácora (rojos antes de implementar) | Harness: unknown | Model: unknown
- 1798441715 | CLAIMED | alexis-4 | checkpoint; next: frontend web/src/features/extraccion y cableado | Harness: unknown | Model: unknown
- 1798441778 | CLAIMED | alexis-4 | Paths extended: +web/src/features/documentos/index.tsx · why: la propuesta vive junto al documento: el panel se monta en el detalle de documentos (QRX-019) | Harness: unknown | Model: unknown
- 1798441907 | CLAIMED | alexis-4 | checkpoint; next: capturas 1280/390, design-critic, uak done con evidencia | Harness: unknown | Model: unknown
- 1798484369 | CLAIMED | alexis-4 | pending decision QRX-020-1798484369; option: Lector de PDF pendiente de decisión humana: sin lector, la extracción cae en captura manual (SinLector); sin dependencia nueva; Why: pyproject no tiene lector PDF; añadir una librería requiere aprobación (SECURITY.md) | Harness: unknown | Model: unknown
- 1798484561 | REVIEW | alexis-4 | done; PR https://github.com/alexxOmarD/Quirox/pull/47; evidence: pytest app/tests/test_extraccion.py verde; suite completa rc=0 (antes del ajuste de lint); build y design-lint PASS; smoke PRODUCT_PASS; uak red RED_OK; capturas .uak-shots/QRX-020 (1280x720 y 390); design-critic 9b0defd: SHIP tras un FIX en 765b93b · red at b110a98: E   AssertionError: assert None == 'GODE561231GR8'; reviewer: - | Harness: unknown | Model: unknown
- 1798485440 | REVIEW | alexis-3 | review; approve; SHA 7a36e46652acb36cc4521a352db2dabb27ad2305; reviewer alexis-3 (checks green) | Harness: unknown | Model: unknown
