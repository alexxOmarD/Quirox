# Spike QRX-005 · Dictado → nota estructurada

Fecha: 2026-12-25 · Alimenta la spec 002 (D1–D11), el ADR 0005 y QRX-016 · Código: `spikes/dictado/`

## Recomendación

1. **Modelo de texto: `claude-opus-5-6`**, el único sin hallazgos inventados (0 en 20 notas). Cuesta unos US$0.017 por consulta. Exige que Anthropic retenga los datos 30 días. **Si se exige retención cero, la alternativa es `claude-opus-5-5`**, al mismo precio, con 1 hallazgo inventado en 15 notas. La muestra es muy chica para afirmar que uno es mejor que el otro.
2. **No usar `claude-haiku-5-5`** para esto. Cuesta unas 28 veces menos, pero inventó un signo clínico y copia tal cual los errores de la transcripción.
3. **Transcripción: sin proveedor elegido todavía.** Whisper `large-v3-turbo` fue el que mejor entendió los términos médicos, pero en CPU no cumple el tiempo de la spec: un audio de 120 s tardó 33 s y el máximo es 20 s. Para producción hace falta GPU o un servicio en la nube, y ninguno de los dos se midió.
4. **Cambiar D6, pero no con la regla de este spike tal cual.** La comparación literal borra diagnósticos correctos. La aproximada los conserva, pero deja pasar errores graves («diabetes tipo 1» cuando se dictó «tipo 2»); ver «Filtros de la spec 002».
5. **Mostrar siempre la transcripción junto a la propuesta.** Ningún filtro cubre el texto libre, y ahí es donde aparecieron los inventos.

## Qué se midió

- 5 dictados ficticios de 22 a 33 s (`spikes/dictado/casos/`): signos completos, signos incompletos sin diagnóstico, autocorrección, negaciones con cifras que no son signos vitales, y una nota sin signos con dos diagnósticos.
- Voz sintética de macOS (`Paulina`, es_MX), sin ruido.
- 3 tamaños de Whisper en local (`faster-whisper`, CPU, int8) en una Mac M5 de 16 GB, más el texto exacto como control.
- La salida de cada modelo se validó contra un schema Pydantic. Las 55 notas lo cumplieron.

## Transcripción

| Whisper | Error por palabra* | Audio de 22–33 s (mediana) | Audio de 120 s | Diagnósticos escritos igual que se dictaron |
|---|---|---|---|---|
| `base` | 33.0 % | 1.2 s | no medido | 2 de 5 |
| `small` | 27.0 % | 2.9 s | 25–30 s | 1 de 5 |
| `large-v3-turbo` | 24.6 % | 5.8 s | 33 s | 3 de 5 |

\* Sirve para comparar entre sí, no como error real: cuenta «120» contra «ciento veinte» como fallo.

Errores con riesgo clínico:
- `base`: presión «130 sobre 85» → «130 sobre 80 y 5»; «trae endoscopia» → «trae en dos copias».
- `small`: «Murphy positivo» → «morfipositivo»; «ingreso a urgencias» → «Diagnóstico a urgencias».
- `large-v3-turbo`: «Murphy» → «morfi»; «hiatal» → «yatal».

## Estructuración

| Modelo | Notas | Signos vitales correctos (antes de D5) | Hallazgos inventados en texto libre† | Tiempo (mediana / máx.)‡ | Costo por consulta§ |
|---|---|---|---|---|---|
| `claude-opus-5-6` | 20 | 68 de 68 | 0 | 3.5 / 4.3 s | US$0.017 |
| `claude-opus-5-5` | 15 (sin `base`) | 51 de 51 | 1 | 3.8 / 4.8 s | US$0.017 |
| `claude-haiku-5-5` | 20 | 67 de 68 | 1 | 3.2 / 5.3 s | US$0.0006 |

† Contados a mano, leyendo las 55 notas. El script solo revisa signos vitales y diagnósticos.
‡ Incluye el arranque de Claude Code; ver Límites.
§ Tokens medidos × precio de lista por millón (entrada/salida): Opus 5.6 y 5.5, US$4/20; Haiku 5.5, US$0.10/0.50. No incluye la transcripción.

**Signos vitales y diagnósticos inventados: 0** en los tres modelos. Los «inventados» que marca `resultados.json` en Haiku (3) son el diagnóstico correcto con la falta de ortografía de Whisper («colesistitis», «apendizectomía»).

**Hallazgos inventados:**
- Haiku con `small`, caso 04: «Signo de Blumberg (Rovsing no mencionado): Burney positivo». Nadie dictó Blumberg ni Rovsing.
- Opus 5.5 con `small`, caso 01: «peristalsis presente (dictado: «morfipositivo»)». Se dictó «Murphy positivo».

Los dos parten de un término mal transcrito. Haiku además agregó comentarios propios en las 4 notas del caso 05, como «(sin resultado descrito en la consulta)». Opus 5.6 reconstruyó bien los términos dañados, pero eso también es adivinar: aquí acertó.

## Filtros de la spec 002

**D5 (signos vitales).** Comprueba que el número se haya dicho, no que sea el correcto. Con «130 sobre 80 y 5» falló en los dos sentidos:
- quitó el 85 correcto de Opus 5.6;
- dejó pasar el 80 equivocado de Haiku.

Conviene mantenerlo, pero no reemplaza la revisión del médico.

**D6 (diagnósticos).** Con las 3 transcripciones de cada diagnóstico:

| Regla | Dictados que conserva | No dictados que deja pasar |
|---|---|---|
| Literal (spec actual) | 6 de 15 | 0 de 42 |
| Aproximada, umbral 0.7 | 15 de 15 | 0 de 42 |

La regla toma cada palabra del diagnóstico de más de 3 letras, busca lo más parecido en la transcripción y se queda con la palabra **peor** respaldada (`respaldo()` en el script). Así «colecistitis aguda» no pasa si se dictó «crónica».

**No adoptarla sin corregir antes estas fallas**, comprobadas con `respaldo()`:

| Diagnóstico propuesto | Se dictó | Resultado |
|---|---|---|
| «diabetes tipo 1» | «diabetes tipo 2» | Pasa (1.00): ignora las palabras de 3 letras o menos y los números |
| «apendicitis aguda» | «se descarta apendicitis aguda» | Pasa (1.00): no entiende negaciones |
| «ERC» | «diagnóstico ERC» | Se borra (0.00): descarta las siglas cortas |

QRX-016 necesita, como mínimo, exigir coincidencia exacta en números y siglas, y casos de prueba con negaciones. El 0 de 42 de la tabla no incluía ninguno de estos casos.

El umbral también es provisional:
- El margen es angosto: el dictado más bajo obtuvo 0.73 y el no dictado más alto, 0.64.
- Se ajustó con los mismos 5 casos con que se probó.
- No entiende contexto: «diabetes» pasaría en el caso 04, donde solo la tuvo el padre.

## Privacidad

Según la documentación de Anthropic consultada el 2026-12-25:
- No entrena con los datos retenidos sin permiso expreso.
- `claude-opus-5-6` requiere 30 días de retención, salvo organizaciones que califiquen para retención cero. `claude-opus-5-5` y `claude-haiku-5-5` no están en esa lista.
- Los schemas de salida estructurada se guardan aparte y con menos protección: no deben llevar datos del paciente. El nuestro solo lleva nombres de campos.

Falta revisar el contrato y su encaje con la LFPDPPP (**sin verificar**). Whisper en local no envía el audio a nadie.

Fuentes: [retención de datos](https://platform.claude.com/docs/en/manage-claude/api-and-data-retention) · [precios](https://platform.claude.com/docs/en/about-claude/pricing)

## Límites

- **Cinco casos con voz sintética y sin ruido.** Un consultorio real será peor. Esto descarta opciones; no demuestra que alguna sea segura.
- **Solo se probó una familia de transcripción**, en tres tamaños. No había llaves de ningún servicio en la nube.
- **La llamada con el SDK (`--via api`) no se ha ejecutado**, por falta de llave. Se midió con `claude -p` (`--via cli`), así que los tiempos y tokens por API pueden variar.
- Los tiempos de Whisper son de una Mac M5. Los de 120 s salieron de una prueba suelta (los 5 dictados unidos y cortados a 120 s, 2 corridas por modelo, con otros procesos activos); no están en `resultados.json` ni los reproduce el script. El servidor de producción no se ha medido.
- Cada combinación se corrió una vez: no se midió la variación entre corridas.

## Pendiente antes de QRX-016

1. El médico decide si acepta 30 días de retención (Opus 5.6) o exige cero (Opus 5.5).
2. Medir al menos un servicio de transcripción en la nube, o Whisper con GPU, con audio real **simulado** (sin pacientes) y ruido de consultorio.
3. Ejecutar `--via api` con una llave de pruebas.
4. Corregir la regla de D6 (números, siglas y negaciones) y volver a fijar su umbral con dictados que no se hayan usado aquí.

## Repetirlo

```bash
# Una nota a partir de un audio
uv run spikes/dictado/dictado.py nota consulta.m4a --via cli
# La medición completa (macOS)
uv run spikes/dictado/dictado.py medir --via cli --whisper base small large-v3-turbo --llm claude-opus-5-6 claude-haiku-5-5
# Recalcular los filtros sin llamar a ningún modelo
uv run spikes/dictado/dictado.py umbral
```
