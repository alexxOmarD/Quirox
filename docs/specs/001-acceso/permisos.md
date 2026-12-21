# Matriz de permisos · spec 001

Roles: **M** médico · **A** asistente · **P** paciente con liga vigente.
Acciones: `L` leer · `C` crear · `E` editar · `—` nada. Todo se limita al consultorio de la sesión o de la liga. Lo que no aparece aquí se niega.

Origen de la fila: **IDEA** = se desprende de `IDEA.md` §2/§4 o de un criterio de `TASKS.md`; **Propuesta** = no verificado, pendiente del anexo `Quirox_idea_v4.md` y del médico piloto.

| Recurso | M | A | P | Origen |
|---|---|---|---|---|
| Consultorio (datos) | L E | L | — | Propuesta |
| Usuario: invitar, desactivar, cambiar rol (3) | C E | — | — | Propuesta |
| Usuario: lista del consultorio | L | L | — | Propuesta |
| Usuario: su propio perfil y contraseña | L E | L E | — | Propuesta |
| Solicitud | L C E | L C E | — (1) | IDEA paso 2 (A); M: propuesta |
| Paciente | L C E | L C E | — | IDEA paso 2 (A crea); resto propuesta |
| Cita | L C E | L C E | — | IDEA paso 2 (A crea); resto propuesta |
| Consulta: capturar borrador y dictado | L C E | L | — | IDEA paso 3 (M); lectura de A: propuesta |
| Consulta: firmar (solo la propia) | C | — | — | IDEA paso 3 · QRX-009 |
| Consulta: adenda | C | — | — | Propuesta |
| Receta | L C E | L | — | IDEA paso 3 (M); lectura de A: propuesta |
| Caso / Cirugía | L C E | L C E | — | IDEA paso 4 (M registra); A: propuesta |
| TrámiteAseguradora | L | L C E | — | IDEA paso 5 (A); lectura de M: propuesta |
| Documento | L C E | L C E | C | IDEA paso 5 (A confirma, P sube) |
| LigaDocumentos: generar, revocar | C E | C E | — | IDEA paso 5 (A); M: propuesta |
| PerfilFiscal / Factura | L | L C E | — (2) | Propuesta |
| Cargo / Pago | L C | L C E | — | IDEA paso 6 (A registra); M: propuesta |
| Caja / Corte | L | L C E | — | IDEA paso 6 (A); lectura de M: propuesta |
| NotaInterna / Pendiente | L C E | L C E | — | Propuesta |
| Bitácora / SolicitudIA: leer la auditoría (4) | L | — | — | Propuesta. Nadie edita ni borra (QRX-011) |
| Consentimiento | L C E (5) | L C E (5) | C (6) | Spec 002 P3, P6, U2b: propuesta |
| Aviso de privacidad (texto vigente) | L | L | L (7) | Spec 002 U1: propuesta. Editarlo es «Consultorio (datos)» |

1. El formulario web público crea una Solicitud **sin** sesión ni liga (`IDEA.md` §4 paso 1). No puede leer nada.
2. El paciente solo sube archivos (fila Documento); los campos extraídos los confirma la asistente.

3. Nadie se desactiva ni se quita el rol a sí mismo, y siempre queda al menos un médico activo.

4. La fila cubre solo leer la auditoría. Crear y resolver una propuesta de IA se autoriza con el permiso de editar el recurso de destino (spec 002, E10).
5. «E» es solo revocar: un consentimiento no se reescribe.
6. El paciente crea el suyo al subir con la liga; no lee ninguno.
7. Es la única lectura del consultorio que permite la liga, junto con los tipos permitidos (spec 001, L7); no es dato del expediente.

Una nota firmada no se edita con ningún rol: solo recibe adendas.

## Cómo se aplica
QRX-009 expresa esta tabla como datos en `app/services/permisos.py`; cada endpoint declara recurso y acción, y el test `permisos_por_rol_siguen_la_matriz` recorre la tabla. Cambiar un permiso cambia primero este archivo.
