# worklog/WL-1798251569-alexis-2-QRX-010-hack.sVCwoJ.md · QRX-010

## Live summary
- Done: pytest app/tests exit 0; lote grande falla con el break y pasa sin él · red at 59da47e: E   AssertionError: assert {'tipo': 'stub'} == {'evento_id':...3466c202f148'} · red at 59da47e: E   AssertionError: assert {'tipo': 'stub'} == {'evento_id':...3466c202f148'}
- Decision: un LISTEN por socket con tope 3 por persona y 100 por proceso; handshake sin refrescar usada_en
- Why: plan 001: NOTIFY ignora RLS; la inactividad debe caducar
- Failing: ninguno
- Commands: uv run pytest -q app/tests/test_tiempo_real.py
- Next: Humano: Auto-merge not explicitly authorized

## History
- 1798251569 | CLAIMED | alexis-2 | claim; next: leer Tests y escribirlos primero | Harness: unknown | Model: unknown
- 1798251588 | CLAIMED | alexis-2 | checkpoint; next: tras el merge de QRX-009: git merge origin/main y escribir los 4 tests de test_tiempo_real.py | Harness: unknown | Model: unknown
- 1798251592 | AVAILABLE | alexis-2 | release; claim released by alexis-2; reason: -; summary kept | Harness: unknown | Model: unknown
- 1798254047 | CLAIMED | alexis-2 | claim; next: escribir los 4 tests de test_tiempo_real.py y ver rojo | Harness: unknown | Model: unknown
- 1798254955 | REVIEW | alexis-2 | done; PR https://github.com/alexxOmarD/Quirox/pull/16; evidence: pytest app/tests: 84 passed (11 nuevos de test_tiempo_real); ruff, tsc y lint web OK; smoke PRODUCT_PASS; security-reviewer sin HIGH (arreglos de MEDIUM/LOW aplicados, sin re-revisar); contrato publicar enviado · red at 59da47e: E   AssertionError: assert {'tipo': 'stub'} == {'evento_id':...3466c202f148'}; reviewer: - | Harness: unknown | Model: unknown
- 1798254961 | REVIEW | alexis-2 | checkpoint; next: Wait for review of SHA 1ae4200 | Harness: unknown | Model: unknown
- 1798256586 | REVIEW | cris-rev | review; reject; SHA 1ae4200e28eb62d73a7e33e15e49a74606179714; reviewer cris-rev; cause timing (checks green) | Harness: claude-code | Model: claude-opus-5-6
- 1798259418 | REVIEW | alexis-2 | done; PR https://github.com/alexxOmarD/Quirox/pull/16; evidence: pytest app/tests exit 0; lote grande falla con el break y pasa sin él · red at 59da47e: E   AssertionError: assert {'tipo': 'stub'} == {'evento_id':...3466c202f148'} · red at 59da47e: E   AssertionError: assert {'tipo': 'stub'} == {'evento_id':...3466c202f148'}; reviewer: - | Harness: unknown | Model: unknown
- 1798335225 | REVIEW | cris-rev | review; approve; SHA 4ea9927e8804fa788d0d4f735564fc6be7782759; reviewer cris-rev (checks green) | Harness: claude-code | Model: claude-opus-5-6
- 1798335241 | REVIEW | cris-rev | merge rechazado; Auto-merge not explicitly authorized | Harness: claude-code | Model: claude-opus-5-6
