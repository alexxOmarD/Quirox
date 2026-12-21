# worklog/WL-1797831186-alexis-1-QRX-001-hack.V4ryq3.md · QRX-001

## Live summary
- Done: uv run pytest -q app/tests/test_health.py && npm --prefix web run build exit 0; smoke PRODUCT_PASS; docker compose sin probar (no hay Docker); CI pendiente · red at 4ab4fe1: >       assert response.json() == {"status": "ok"}
- Decision: HTML-PDF con xhtml2pdf (WeasyPrint pide pango, no instalado)
- Why: guard marathon bloquea dependencias nuevas a agentes
- Failing: UAK_GUARD: blocked, marathon mode: a new dependency needs uak decision
- Commands: bash <notas>/qrx-001-deps.sh (lo corre el humano)
- Next: Another agent reviews https://github.com/alexxOmarD/Quirox/pull/4; run .uak/bin/smoke

## History
- 1797831186 | CLAIMED | alexis-1 | claim; next: seguir STACK.md fastapi-react; tests rojos de app/tests/test_health.py | Harness: unknown | Model: unknown
- 1797831372 | CLAIMED | alexis-1 | pending decision QRX-001-1797831372; option: Instalar las dependencias de QRX-001 (lista en sus criterios; PDF con xhtml2pdf, sin libs de sistema); Why: guard bloquea uv add y npm install a agentes en marathon; las corre el humano con qrx-001-deps.sh | Harness: claude-code | Model: claude-sonnet-5-5
- 1797831375 | CLAIMED | alexis-1 | checkpoint; next: tras instalar: uak red QRX-001, implementar ready, web/, uak deploy --write, CI, init-smoke, ADR 0001 | Harness: claude-code | Model: claude-sonnet-5-5
- 1797831513 | CLAIMED | alexis-1 | heartbeat; lease until 1797845913 | Harness: claude-code | Model: claude-sonnet-5-5
- 1797832046 | REVIEW | alexis-1 | done; PR https://github.com/alexxOmarD/Quirox/pull/4; evidence: uv run pytest -q app/tests/test_health.py && npm --prefix web run build exit 0; smoke PRODUCT_PASS; docker compose sin probar (no hay Docker); CI pendiente · red at 4ab4fe1: >       assert response.json() == {"status": "ok"}; reviewer: - | Harness: claude-code | Model: claude-sonnet-5-5
- 1797832057 | REVIEW | alexis-1 | pending decision QRX-001-1797832057; option: Conservar .dockerignore (fuera de Paths) y que un humano lo acepte al integrar; Why: lo genera uak deploy --write, que pide el criterio; sin él COPY . . metería .env y .venv en la imagen | Harness: claude-code | Model: claude-sonnet-5-5
