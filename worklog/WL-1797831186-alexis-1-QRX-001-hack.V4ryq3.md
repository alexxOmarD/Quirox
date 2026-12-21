# worklog/WL-1797831186-alexis-1-QRX-001-hack.V4ryq3.md · QRX-001

## Live summary
- Done: worktree; stubs, tests y docker-compose sin commit; createdb quirox_test
- Decision: HTML-PDF con xhtml2pdf (WeasyPrint pide pango, no instalado)
- Why: guard marathon bloquea dependencias nuevas a agentes
- Failing: UAK_GUARD: blocked, marathon mode: a new dependency needs uak decision
- Commands: bash <notas>/qrx-001-deps.sh (lo corre el humano)
- Next: tras instalar: uak red QRX-001, implementar ready, web/, uak deploy --write, CI, init-smoke, ADR 0001

## History
- 1797831186 | CLAIMED | alexis-1 | claim; next: seguir STACK.md fastapi-react; tests rojos de app/tests/test_health.py | Harness: unknown | Model: unknown
- 1797831372 | CLAIMED | alexis-1 | pending decision QRX-001-1797831372; option: Instalar las dependencias de QRX-001 (lista en sus criterios; PDF con xhtml2pdf, sin libs de sistema); Why: guard bloquea uv add y npm install a agentes en marathon; las corre el humano con qrx-001-deps.sh | Harness: claude-code | Model: claude-sonnet-5-5
- 1797831375 | CLAIMED | alexis-1 | checkpoint; next: tras instalar: uak red QRX-001, implementar ready, web/, uak deploy --write, CI, init-smoke, ADR 0001 | Harness: claude-code | Model: claude-sonnet-5-5
- 1797831513 | CLAIMED | alexis-1 | heartbeat; lease until 1797845913 | Harness: claude-code | Model: claude-sonnet-5-5
