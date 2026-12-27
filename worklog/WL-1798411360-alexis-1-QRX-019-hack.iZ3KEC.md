# worklog/WL-1798411360-alexis-1-QRX-019-hack.iZ3KEC.md · QRX-019

## Live summary
- Done: backend: POST /api/ligas, GET/POST /api/ligas/{token}(/documentos) públicos, subida del consultorio, listar, confirmar, rechazar, url firmada y descarga con attachment/nosniff/CSP sandbox; app/main.py: setdefault del CSP (uak extend)
- Decision: núcleo sin imágenes: sin Pillow no hay recodificado ni límite de píxeles (U9, U18); escáner = interfaz con Fake y EscanerPendiente por omisión, nada se descarga sin limpio; la descarga exige sesión además de firma, así la lista pública no cambia
- Why: un agente no puede instalar dependencias; no hay motor de escaneo elegido (ADR 0004)
- Failing: ninguno
- Commands: uv run pytest -q app/tests
- Next: web/src/features/documentos (bandeja por revisar, generar liga, confirmar/rechazar, descargar) y liga-paciente (publica: aviso, casilla ia_terceros, subir); capturas; critic; security

## History
- 1798411360 | CLAIMED | alexis-1 | claim; next: token de la liga y su validación; lessons shown #5 | Harness: unknown | Model: unknown
- 1798411662 | CLAIMED | alexis-1 | Paths extended: +app/main.py · why: U12 exige Content-Security-Policy: sandbox en la descarga y security_headers lo pisa en toda respuesta; un cambio de una línea (setdefault) en ese middleware | Harness: unknown | Model: unknown
- 1798411705 | CLAIMED | alexis-1 | checkpoint; next: web/src/features/documentos (bandeja por revisar, generar liga, confirmar/rechazar, descargar) y liga-paciente (publica: aviso, casilla ia_terceros, subir); capturas; critic; security | Harness: unknown | Model: unknown
