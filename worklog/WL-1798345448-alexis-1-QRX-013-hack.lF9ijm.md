# worklog/WL-1798345448-alexis-1-QRX-013-hack.lF9ijm.md · QRX-013

## Live summary
- Done: backend: POST /api/solicitudes (folio SOL-000123 por consultorio con candado, consentimiento con versión del aviso, evento solicitud.creada solo ids, wa.me, límite 5/15min por IP aparte del login, señuelo web)
- Decision: consultorio por slug en el cuerpo (auth_consultorio_por_slug); sin aviso vigente responde 503; wa.me sin número porque no hay columna ni ajuste
- Why: no hay migraciones ni funciones nuevas: la lista pública y las funciones previas siguen cerradas
- Failing: ninguno
- Commands: uv run pytest -q app/tests
- Next: pantallas: formulario-publico (publica(hash)) y bandeja de solicitudes con realtime; capturas; critic; security

## History
- 1798345448 | CLAIMED | alexis-1 | claim; next: escribir el generador de folio en app/services/solicitudes.py; lessons shown #5 | Harness: unknown | Model: unknown
- 1798345732 | CLAIMED | alexis-1 | checkpoint; next: pantallas: formulario-publico (publica(hash)) y bandeja de solicitudes con realtime; capturas; critic; security | Harness: unknown | Model: unknown
