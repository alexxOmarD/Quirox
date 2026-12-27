# Amended tasks (uak plan --amend)

Append-only; the last section of an ID replaces its section in the backlog. Why: Paths can grow before review.


## QRX-019 · Liga de documentos y expediente del paciente (paso 5)

- **Type:** feature
- **Priority:** P0
- **Estimate:** 1 day
- **Rubric / Spec:** IDEA.md §4 paso 5 · `docs/specs/002-expediente-ia/`
- **Depends on:** QRX-001, QRX-003, QRX-007, QRX-008, QRX-009
- **Uses contract:** QRX-010, QRX-012
- **Paths:** app/routers/documentos.py, app/services/documentos.py, app/services/almacenamiento.py, app/tests/test_documentos.py, web/src/features/documentos/, web/src/features/liga-paciente/, app/main.py
- **Freeze-Allowed:** no
- **Acceptance:** La asistente genera una liga con token de un solo paciente y vencimiento; el paciente sube fotos o PDFs sin cuenta, Solo tipos y tamaños permitidos; el archivo nunca se sirve desde una URL pública sin firma, Los archivos caen en el expediente como "por revisar"; la asistente los confirma, Interfaz de almacenamiento con Fake (disco local en desarrollo), Es una sola tarea porque la liga, la subida y el almacenamiento comparten el mismo control de acceso, Revisión de `security-reviewer` sin hallazgos HIGH, Recipe: detail · Hero: expediente de documentos
- **Tests:** liga_vencida_rechaza_la_subida, liga_de_un_paciente_no_sube_a_otro, rechaza_archivo_de_tipo_no_permitido, documento_subido_queda_por_revisar
- **Verify:** `uv run pytest -q app/tests/test_documentos.py && npm --prefix web run build && bash .uak/bin/design-lint`
- **Next step:** escribir la generación y validación del token de la liga

