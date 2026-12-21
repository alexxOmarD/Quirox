# Shared-file owners

One writer per shared file. Others ask the owner with `uak msg ID --kind request`. Patterns are relative, with no spaces; directories end in `/`.
An owner is not a prerequisite for everyone: consumers work on published contracts and mocks. To transfer ownership, open a PR to main.

| Pattern | Owner task |
|---|---|
| pyproject.toml | QRX-001 |
| uv.lock | QRX-001 |
| web/package.json | QRX-001 |
| web/package-lock.json | QRX-001 |
| app/main.py | QRX-001 |
| app/config.py | QRX-001 |
| app/db.py | QRX-001 |
| docker-compose.yml | QRX-001 |
| .github/workflows/ | QRX-001 |
| .uak/PROJECT.md | QRX-001 |
| app/schemas/ | QRX-007 |
| app/models/ | QRX-007 |
| migrations/ | QRX-009 |
| web/src/lib/types.ts | QRX-007 |
| web/DESIGN.md | QRX-008 |
| web/src/App.tsx | QRX-008 |
| web/src/index.css | QRX-008 |
| web/src/lib/ui/ | QRX-008 |
| app/deps.py | QRX-009 |
| app/services/tiempo_real.py | QRX-010 |
| web/src/lib/realtime.ts | QRX-010 |
| app/services/bitacora.py | QRX-011 |
| app/services/proveedores_ia.py | QRX-016 |
| app/services/pdf.py | QRX-017 |
| docs/contracts/ | QRX-007 |
