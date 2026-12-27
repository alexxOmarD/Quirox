# worklog/WL-1798256481-alexis-2-QRX-032-hack.nLhIHL.md · QRX-032

## Live summary
- Done: human merge
- Decision: la feature exporta publica(hash) para que App.tsx muestre #/invitacion/<token> sin barra
- Why: quien acepta aún no tiene cuenta
- Failing: ninguno
- Commands: npm --prefix web run build; bash .uak/bin/design-lint
- Next: Integrated in main: f75ba251003555ee72d655f441b1c5e80b3ced34; claim next P0

## History
- 1798256481 | CLAIMED | alexis-2 | claim; next: leer spec 001 I1-I8 y escribir test_usuarios.py, ver rojo | Harness: unknown | Model: unknown
- 1798256993 | CLAIMED | alexis-2 | checkpoint; next: tras el merge de QRX-008: merge origin/main, web/src/features/invitacion con el kit, capturas, design-critic, done | Harness: unknown | Model: unknown
- 1798340477 | CLAIMED | alexis-2 | heartbeat; lease until 1798354877 | Harness: unknown | Model: unknown
- 1798340716 | CLAIMED | alexis-2 | checkpoint; next: tras mezclar PR 25: arreglar App.tsx (id por carpeta, primer segmento del hash, publica), capturas, design-critic, done | Harness: unknown | Model: unknown
- 1798341316 | CLAIMED | alexis-2 | pending decision QRX-032-1798341316; option: Aceptar el riesgo residual de enumeración y ocupación de correos por un médico (invitar con cualquier correo); Why: uq_usuarios_correo es global y no hay verificación de correo hasta tener proveedor de correo; I8 oculta el resultado a ajenos pero no al médico que invita y acepta. Mitigar con tope por médico y revocar liga en tareas de seguimiento | Harness: unknown | Model: unknown
- 1798341333 | REVIEW | alexis-2 | done; PR https://github.com/alexxOmarD/Quirox/pull/26; evidence: pytest app/tests exit 0; build y design-lint exit 0; smoke PRODUCT_PASS; design-critic SHIP f9c4f86; security-reviewer sin HIGH · red at cef5d0f: E   assert 200 == 201; reviewer: - | Harness: unknown | Model: unknown
- 1798342556 | REVIEW | alexis-3 | review; approve; SHA ee479341f2e83169c687597067fb2f6aa0b4225e; reviewer alexis-3 (checks green) | Harness: unknown | Model: unknown
- 1798345150 | INTEGRATED | alexis-2 | done; PR https://github.com/alexxOmarD/Quirox/pull/26; evidence: human merge; reviewer: alexis-3 | Harness: unknown | Model: unknown
