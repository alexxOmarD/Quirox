# ADR 0005 · Proveedores de IA: interfaces propias con Fake, proveedor intercambiable y la IA solo propone

- Status: proposed · Date: 2026-12-20 · Decider: crisMmolina

## Context
`IDEA.md` §7 usa tres servicios externos de IA, todos **[To validate]**: voz → texto (dictado), texto → nota estructurada, e imagen o PDF → campos (póliza, constancia fiscal). Nombra «Whisper o equivalente» y «Claude API» solo como ejemplos. Fuerzas:
- Principio 4 de `PROJECT.md`: el LLM nunca produce un número clave, diagnósticos ni dosis; solo borradores que una persona acepta, con bitácora.
- Principio 6: datos de salud sensibles (LFPDPPP 2025). Enviar audio, transcripciones e imágenes a un tercero es el mayor riesgo de privacidad de esta spec.
- `marathon.md`: la salida del LLM no es confiable; toda dependencia externa lleva un Fake con estado, tiempos máximos y modo degradado.
- Los spikes QRX-005 y QRX-006 aún no reportan exactitud, latencia ni costo. No hay precios ni condiciones de ningún proveedor verificados.

## Decision
1. **Tres interfaces propias** en `app/services/proveedores_ia.py`: `Transcriptor` (audio → texto), `ModeloDeTexto` (texto → objeto que cumple un schema) y `ModeloDeVision` (imagen → objeto que cumple un schema). Cada una con un Fake con estado; CI nunca llama a un proveedor real.
2. **Ningún proveedor queda elegido en este ADR.** Se elige por interfaz con los resultados de QRX-005 y QRX-006 y los requisitos de abajo, y se configura por entorno. Las tres interfaces pueden tener proveedores distintos.
3. **Un único punto de entrada** que aplica siempre: IA habilitada para el consultorio y consentimiento del paciente → envío mínimo sin identificadores → tiempo máximo y un reintento → validación contra schema estricto → filtros deterministas → bitácora de IA. Si algo falla, captura manual.
4. **La IA solo propone.** Las propuestas viven aparte y solo entran al expediente cuando una persona las acepta o edita. Los schemas no tienen `imc`, medicamentos, dosis ni dinero. Receta, cargos, pagos, caja y trámites no pueden importar este módulo (test de arquitectura).
5. **Sin herramientas.** El modelo no recibe funciones, acceso a la red ni a la base; el contenido del audio o del documento va separado de las instrucciones y se trata como dato.
6. **Primero lo determinista.** La constancia fiscal se lee con parser de texto y QR; el modelo con visión es solo respaldo (QRX-020).
7. **Apagado por omisión.** `ia_habilitada` por consultorio y un interruptor global por entorno.

**Requisitos que debe cumplir un proveedor antes de recibir un dato real (por comprobar en su contrato; ninguno verificado todavía):**
- No usa los datos enviados para entrenar modelos.
- Retención de entradas y salidas acotada y conocida, de preferencia nula.
- Contrato de tratamiento de datos que permita al médico cumplir la LFPDPPP como responsable **[sin verificar: requisitos exactos de la ley para encargados y envíos fuera de México]**.
- Cifrado en tránsito; llaves por entorno, rotables, con el dueño definido (`IDEA.md` §7 lo deja pendiente).
- Salida estructurada o JSON confiable en español; exactitud y «campos inventados = 0» medidos en los spikes.
- Latencia dentro de {tiempo máximo IA} y costo por consulta medido.

## Alternatives
- **Llamar al SDK de un proveedor directamente desde los servicios**: menos código, pero amarra las pruebas y el producto a un proveedor, y dispersa las reglas (consentimiento, schema, bitácora) por varios archivos.
- **Un solo proveedor multimodal para todo (audio → nota en un paso)**: menos piezas, pero sin transcripción intermedia no se pueden aplicar los filtros extractivos (D5, D6) ni mostrarle al médico qué se entendió.
- **Modelos alojados por nosotros (transcripción y LLM locales)**: ningún dato sale a terceros, que es lo mejor para privacidad, pero exige infraestructura con GPU y operación que el piloto no tiene, y la calidad en español médico está sin medir. Queda como salida si ningún proveedor cumple los requisitos; la interfaz lo permite.
- **No usar IA**: siempre disponible como modo degradado; se pierde el diferenciador 3 de `IDEA.md` §1.
- **Dejar que la IA escriba directo en la nota**: descartado por el principio 4.

## Consequences
- Fácil: cambiar o apagar un proveedor sin tocar la lógica; probar todo con Fakes; auditar cada sugerencia; medir aceptadas, editadas y descartadas.
- Difícil: mantener adaptadores por proveedor y sus diferencias de salida estructurada; las instrucciones y los schemas se versionan y se vuelven a medir con cada cambio de modelo; los filtros extractivos pueden quitar campos correctos cuando la transcripción falla (el médico los captura a mano).
- Riesgo que queda: el cumplimiento del proveedor depende de su contrato, no de un test; los textos libres no tienen filtro determinista.
- Cómo revertir: apagar el interruptor (la app sigue a mano); cambiar de proveedor es configuración más un adaptador.
- Pendiente para aceptar este ADR: resultados de QRX-005 y QRX-006, proveedor por interfaz, revisión de su contrato, dueño de las llaves y respuesta a las preguntas legales de `spec.md`.
