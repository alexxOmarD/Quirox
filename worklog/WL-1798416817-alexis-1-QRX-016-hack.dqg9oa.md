# worklog/WL-1798416817-alexis-1-QRX-016-hack.dqg9oa.md · QRX-016

## Live summary
- Done: backend: interfaces+Fakes, dictado D1-D10, P4/P5/P8/P9, E11, 56 tests verdes
- Decision: Fakes only; sin proveedor real (SinProveedor falla -> captura manual); D6 literal, negaciones sin cubrir; reintento manual, sin reintento automático
- Why: ADR 0005 proposed, sin proveedor elegido ni llaves
- Failing: ninguna
- Commands: uv run pytest app/tests
- Next: web: boton de dictado en Editor.tsx + features/dictado

## History
- 1798416817 | CLAIMED | alexis-1 | claim; next: definir Transcriptor y Estructurador en app/services/proveedores_ia.py con Fakes; lessons shown #5 | Harness: unknown | Model: unknown
- 1798417011 | CLAIMED | alexis-1 | Paths extended: +app/services/almacenamiento.py · why: LimiteDeCuerpo solo cubre las rutas de documentos; el audio de dictado necesita el mismo tope de cuerpo (hallazgo MEDIUM de QRX-019): una línea en el regex | Harness: unknown | Model: unknown
- 1798417015 | CLAIMED | alexis-1 | Paths extended: +web/src/features/consulta/Editor.tsx · why: el botón de dictado vive en la nota (QRX-015, ya integrada): un botón en el encabezado del editor y que la nota recargue tras aceptar la propuesta | Harness: unknown | Model: unknown
- 1798417018 | CLAIMED | alexis-1 | Paths extended: +web/src/features/consulta/index.tsx · why: el editor se reinicia con la nota que devuelve aceptar la propuesta (key por versión) | Harness: unknown | Model: unknown
- 1798417391 | CLAIMED | alexis-1 | checkpoint; next: web: boton de dictado en Editor.tsx + features/dictado | Harness: unknown | Model: unknown
