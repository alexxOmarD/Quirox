# DECISIONS

Coordination decisions on the claims branch.
Why: a reversible option after 15 min keeps work moving.
- 1797831375 | QRX-001 | HTML-PDF con xhtml2pdf (WeasyPrint pide pango, no instalado) | Why: guard marathon bloquea dependencias nuevas a agentes
- 1797831734 | QRX-002 | sesión opaca en cookie; filtro en servicios + RLS; argon2id | Why: revocación inmediata y aislamiento en la base
- 1797831846 | QRX-003 | IA solo propone; propuesta separada de la nota; escaneo separado del estado por revisar; legal no verificado va a Open questions | Why: principios 4, 6 y 7 de PROJECT.md; contrato de spec 001 sobre archivos
- 1797831895 | QRX-004 | reversos con signo contrario; saldo derivado; reparto con coaseguro monto o pb y redondeo (base*pb+5000)//10000; duplicado por paciente+forma+referencia | Why: append-only deja intacto un corte cerrado y hace el saldo una suma simple
- 1797831927 | QRX-003 | entrega de archivos por servicio propio con URL HMAC en origen aparte; ningun proveedor elegido hasta spikes; propuesta de IA separada del expediente | Why: contrato spec 001; sin precios ni contratos verificados
- 1797831957 | QRX-003 | sin cambios | Why: -
- 1797831964 | QRX-004 | servicios libro/caja/tramites no se importan, se comunican por tablas de QRX-007; candados consultivos; corte como acta | Why: QRX-021 y QRX-022 corren en paralelo y quirox_app no tiene UPDATE en el libro
- 1797831996 | QRX-004 | contrato #14 enviado a QRX-007/021/022/023 | Why: plan.md §Data fija tablas y permisos de la migración inicial
- 1797832064 | QRX-001 | xhtml2pdf, argon2-cffi, TS ~6.0, ESLint | Why: ADR 0001
- 1797832191 | QRX-001 | Postgres en uak.yml región product-checks | Why: gates sin base
- 1797832279 | deadline decision/QRX-001-1797831372/1797832272 | BLOCKED_OTHER_TASK | Option: Instalar las dependencias de QRX-001 (lista en sus criterios; PDF con xhtml2pdf, sin libs de sistema); Why: guard bloquea uv add y npm install a agentes en marathon; las corre el humano con qrx-001-deps.sh; no money, accounts, publishing or scope expansion.
- 1797832298 | deadline decision/QRX-002-1797831381/1797832281 | BLOCKED_OTHER_TASK | Option: argon2id (argon2-cffi) para contraseñas, propuesto en ADR 0002; lo agrega QRX-001; Why: no revocable JWT descartado; hash con coste de memoria; dependencia nueva a revisar por humano; no money, accounts, publishing or scope expansion.
- 1797832453 | QRX-003 | propuestas de IA se autorizan por recurso de destino; finalidades separadas en la liga | Why: matriz permisos.md de spec 001 niega SolicitudIA a la asistente
- 1797832472 | QRX-004 | regla de vigencia: solo líneas y pagos vigentes reciben o dan aplicaciones; agregados siguen siendo sumas sin filtro | Why: sin ella un depósito caía en una línea revertida y un pago revertido conservaba monto aplicable
- 1797833224 | deadline decision/QRX-001-1797832057/1797832957 | BLOCKED_OTHER_TASK | Option: Conservar .dockerignore (fuera de Paths) y que un humano lo acepte al integrar; Why: lo genera uak deploy --write, que pide el criterio; sin él COPY . . metería .env y .venv en la imagen; no money, accounts, publishing or scope expansion.
- 1797833224 | deadline decision/QRX-001-1797832188/1797833088 | BLOCKED_OTHER_TASK | Option: Tocar la región product-checks de .github/workflows/uak.yml (PostgreSQL para el smoke); Why: el check gates fallaba sin base; OWNERS asigna .github/workflows/ a QRX-001; solo agrega un servicio; no money, accounts, publishing or scope expansion.
- 1797833279 | QRX-002 | tres cambios a permisos.md aceptados con cris-1 | Why: spec 002 E6/P3/U1 los necesitan
- 1797840279 | deadline abandoned/QRX-003.rejected/1797833373 | ABANDONED | QRX-003 abandoned: owner cris-1 not seen for 117 min; Claim kept, nothing released.
- 1797840361 | QRX-003 | consentimiento como libro de solo agregar; último registro por finalidad manda; revocar por paciente | Why: revocar B revivía A y los datos volvían a salir al proveedor
- 1797877673 | QRX-001 | recorded INTEGRATED without a review by alexis | Why: PR mezclado por una persona; aprobado antes por otro agente en claims
- 1797877679 | QRX-002 | recorded INTEGRATED without a review by alexis | Why: PR mezclado por una persona; aprobado antes por otro agente en claims
- 1797877697 | QRX-003 | recorded INTEGRATED without a review by alexis | Why: PR mezclado por una persona; aprobado antes por otro agente en claims
- 1797877703 | QRX-004 | recorded INTEGRATED without a review by alexis | Why: PR mezclado por una persona; aprobado antes por otro agente en claims
- 1797882334 | QRX-007 | RLS y permisos en la migración; funciones previas a la sesión quedan para QRX-009 | Why: sus firmas las define el login
- 1797901064 | QRX-033 | recorded INTEGRATED without a review by alexis | Why: PR 8 mezclado por una persona; aprobado antes por otro agente en claims
- 1798234919 | deadline abandoned/QRX-007.rejected/1798234843 | ABANDONED | QRX-007 abandoned: owner alexis-2 not seen for 4678 min; Claim kept, nothing released.
- 1798235953 | QRX-007 | renglones de receta y corte solo en la transacción de su encabezado (now()) | Why: la app no puede escribir emitida_en ni cerrado_en; sobrevive savepoints
- 1798236048 | QRX-005 | Opus 5.6 u Opus 5.5 según retención; transcriptor sin elegir; D6 aproximada 0.7 provisional | Why: 0 inventados en 20 notas; Whisper en CPU tarda 33 s con 120 s de audio; D6 literal borra 9 de 15 diagnósticos correctos
- 1798237384 | QRX-006 | sin modelo primero; Haiku 5.5 para fotos | Why: 0 equivocados en 36 lecturas y 34 veces más barato
- 1798237981 | QRX-007 | recorded INTEGRATED without a review by crisMmolina | Why: PR 6 mezclado por mí; cris-rev lo aprobó en claims en 15da005
- 1798238050 | QRX-005 | recorded INTEGRATED without a review by crisMmolina | Why: PR 9 mezclado por mí; cris-rev lo aprobó en claims en e7fc004
- 1798238074 | QRX-006 | recorded INTEGRATED without a review by crisMmolina | Why: PR 10 mezclado por mí sin revisión previa; queda pendiente
- 1798238750 | QRX-009 | login UI espera QRX-008; dos URLs de base | Why: sin DESIGN.md; el dueño evade RLS
- 1798251588 | QRX-010 | esperar a que QRX-009 llegue a main: QRX-010 usa get_db con RLS, la cookie de sesión y origen_valido de app/deps.py | Why: esos contratos cambian app/db.py y app/deps.py en feat/qrx-009 (aprobada, falta el merge humano)
- 1798252147 | QRX-009 | recorded INTEGRATED without a review by crisMmolina | Why: PR 11 mezclado por mí; cris-rev lo aprobó en claims en 8723010
- 1798253759 | deadline decision/QRX-008-1798252723/1798253623 | BLOCKED_OTHER_TASK | Option: Direction 3 · Ficha (oscura); Why: Elegida por Alexis Omar al ver las capturas (galería R1, v3). Excepción: IDEA.md §0 fija tema claro como requisito del cliente; la persona eligió la dirección oscura y la confirmó en el chat; no money, accounts, publishing or scope expansion.
