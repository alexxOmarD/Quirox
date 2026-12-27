# worklog/WL-1798348187-alexis-1-QRX-014-hack.XBGg3d.md · QRX-014

## Live summary
- Done: backend: POST /api/citas (paciente o solicitud, duplicado por teléfono, P2c), GET /api/citas por rango, /opciones, confirmar, cancelar, PATCH reprogramar; 409 por ex_citas_sin_empalmes; eventos cita.creada y cita.actualizada solo ids
- Decision: el empalme lo decide la base y se traduce SQLSTATE 23P01 a 409; sin migraciones
- Why: dos asistentes a la vez no pueden pasar
- Failing: ninguno
- Commands: uv run pytest -q app/tests
- Next: pantalla web/src/features/calendario: semana por médico y sede, solicitudes arrastrables o elegibles, drop crea cita, arrastrar cita reprograma; capturas; critic; security

## History
- 1798348187 | CLAIMED | alexis-1 | claim; next: escribir el test de empalme [inicio, fin) contra Postgres; lessons shown #5 | Harness: unknown | Model: unknown
- 1798348326 | CLAIMED | alexis-1 | checkpoint; next: pantalla web/src/features/calendario: semana por médico y sede, solicitudes arrastrables o elegibles, drop crea cita, arrastrar cita reprograma; capturas; critic; security | Harness: unknown | Model: unknown
