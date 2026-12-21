# Plan 001 · Acceso, roles y aislamiento por consultorio

## Design
La aplicación autenticada tiene un solo origen: FastAPI sirve la API y `web/dist`; en desarrollo Vite usa proxy. La única posible excepción es el formulario público `POST /api/solicitudes`, que `IDEA.md` §4 sitúa «en la web del doctor»: no usa cookie, así que no exige `Origin` propio, lleva su propio límite por IP, tamaño máximo y control de abuso, y si vive en otro dominio se le permite CORS solo a ese origen, sin credenciales (pregunta abierta).

1. **Sesión** opaca guardada en PostgreSQL y enviada en cookie (ADR 0002). Se descartó JWT porque no permite cerrar la sesión de inmediato.
2. **`app/deps.py`** resuelve la cookie una vez por petición: `usuario_actual` (id, rol, consultorio) y `consultorio_actual`. Al abrir cada transacción fija `app.consultorio_id` con `SET LOCAL` (vía `set_config(..., true)`).
3. **Permisos** en `app/services/permisos.py`, con la tabla de `permisos.md`; cada endpoint declara `requiere(recurso, accion)`. Sin declaración ni lista pública, el test de arquitectura falla.
4. **Aislamiento** en dos capas: filtro `consultorio_id` en servicios y Row Level Security en PostgreSQL (ADR 0003). Solo filtrar en servicios se descartó porque un `WHERE` olvidado filtra datos.

**Endpoints públicos (lista cerrada):** `GET /api/health`, `GET /api/ready`, `POST /api/auth/login`, `POST /api/invitaciones/aceptar`, `GET /api/ligas/{token}`, `POST /api/ligas/{token}/documentos`, `POST /api/solicitudes`, los archivos estáticos de la web.

**Alta inicial:** un comando del operador crea el consultorio y su primer médico, con la contraseña leída de la terminal (nunca en argumentos ni en el repo).

## Data and migrations
QRX-009 **no** tiene `migrations/` ni `app/models/` en sus Paths: son de QRX-007. La migración inicial de QRX-007 debe incluir lo siguiente.

| Tabla | Campos de acceso | RLS |
|---|---|---|
| `consultorios` | id, nombre, slug público | sí (por `id`) |
| `usuarios` | consultorio_id, correo (único global, en minúsculas), hash, rol, activo, cédula, institución | sí |
| `sesiones` | consultorio_id, usuario_id, token_hash (único), creada_en, usada_en, expira_en, revocada_en | sí |
| `invitaciones` | consultorio_id, creada_por, correo, rol, token_hash, expira_en, usada_en, revocada_en | sí |
| `ligas_documentos` | consultorio_id, paciente_id, token_hash, expira_en, revocada_en | sí |
| `intentos_login` | hash(correo), IP (del proxy de confianza), momento | no: ocurre antes de conocer el consultorio; sin datos en claro del correo |

Además: roles de base `quirox_owner` (migra), `quirox_app` (la aplicación) y `quirox_auth` (sin login, dueño de las funciones previas a la sesión); políticas RLS; llaves foráneas compuestas `(consultorio_id, id)`; unicidades por consultorio. Detalle en ADR 0003.

2FA (QRX-030) agrega después, en su propia migración (expand): secreto TOTP cifrado con llave del entorno y hashes de códigos de respaldo. Es aditiva y reversible.

## Contracts
| Endpoint | Entrada | Respuesta |
|---|---|---|
| `POST /api/auth/login` | correo, contraseña | 200 `{usuario}` + cookie · 401 · 429 |
| `POST /api/auth/logout` | — | 204, sesión revocada |
| `GET /api/auth/yo` | — | `{id, nombre, rol, consultorio_id}` · 401 |
| `POST /api/auth/contrasena` | actual, nueva | 204, revoca las demás sesiones |
| `POST /api/invitaciones` | correo, rol | 201 con la liga (una sola vez) · 403 |
| `POST /api/invitaciones/aceptar` | token en el cuerpo, nombre, contraseña | 201 · 410 |
| `GET /api/usuarios` · `POST /api/usuarios/{id}/desactivar` | — | 200 / 204 |
| `POST /api/usuarios/{id}/rol` | rol | 204 · 403 · 409 |
| `POST /api/ligas` · `DELETE /api/ligas/{id}` | paciente_id | 201 con la liga (una sola vez) / 204 |
| `GET /api/ligas/{token}` | — | 200 `{aviso, finalidades, tipos_permitidos}` sin datos del paciente · 410 |
| `POST /api/ligas/{token}/documentos` | archivo (spec 002) | 201 · 410 |

La liga de invitación lleva el token en el fragmento (`/invitacion#token`), que el navegador no envía al servidor. La ruta de subida conserva el token en la URL porque así lo fija `IDEA.md` §4; la liga que recibe el paciente también usa fragmento.

**Lo que consumen otras tareas** (QRX-010, 011, 012, 019 y todos los routers):
- `usuario_actual -> Usuario{id, rol, consultorio_id}` · 401 sin sesión.
- `consultorio_actual -> UUID`, con el consultorio ya fijado en la transacción.
- WebSocket (QRX-010): autentica con la misma cookie, **exige `Origin` propio en el handshake**, publica solo al consultorio de la sesión; como `LISTEN/NOTIFY` ignora RLS, el `NOTIFY` lleva solo `{consultorio_id, evento_id}` y antes de enviar se relee el evento bajo RLS con el contexto del suscriptor; cierra la conexión si la sesión se revoca o expira.
- Archivos subidos (spec 002, QRX-003/019): nunca se sirven desde el origen de la aplicación sin aislar; origen aparte o URL firmada, con `Content-Disposition: attachment`, `X-Content-Type-Options: nosniff` y `CSP: sandbox`. Un SVG o HTML de un paciente ejecutado en el origen de la app robaría la sesión del médico.
- Bitácora (QRX-011): `login_ok`, `login_fallido`, `bloqueo`, `logout`, `invitacion_creada`, `invitacion_aceptada`, `usuario_desactivado`, `liga_creada`, `liga_revocada`, con ids, nunca correos ni tokens. QRX-009 va antes que QRX-011: hasta entonces, log estructurado.

## Threat model (STRIDE)
| Threat | Vector | Mitigation | Test |
|---|---|---|---|
| Spoofing (**suplantación**) | Adivinar contraseñas; credenciales filtradas; CSRF desde otro sitio; liga de paciente o invitación reenviada o adivinada | argon2id; límite por correo+IP y por IP, demora por cuenta; respuesta uniforme; 2FA para el médico (QRX-030); `SameSite=Lax` **y** verificación de `Origin` en escrituras; ningún `GET` cambia estado; tokens aleatorios de 256 bits, con vencimiento y revocables | `demasiados_intentos_bloquean_temporalmente`, `escritura_de_otro_origen_se_rechaza` |
| Tampering | El cliente envía `consultorio_id` o `rol`; escritura sobre registro ajeno; referencia cruzada entre consultorios | Consultorio y rol salen de la sesión; schemas rechazan campos extra; `WITH CHECK` en RLS; llaves foráneas compuestas | `rol_y_consultorio_no_se_toman_del_cliente`, `referencia_a_otro_consultorio_se_rechaza` |
| Repudiation | Alguien niega haber firmado, cobrado o invitado | Cuenta por persona; eventos de acceso a la bitácora de solo agregar (QRX-011); las notas firmadas solo reciben adendas | `registra_quien_hizo_que_y_cuando` |
| Information disclosure (**fuga entre consultorios**) | `WHERE` olvidado; id de otro consultorio en la URL; contexto heredado en una conexión del pool; rol de base que evade RLS; errores o unicidades que confirman existencia; tokens en logs y `Referer` | Servicios + RLS; `SET LOCAL` por transacción; rol sin privilegios comprobado en `/api/ready`; 404 para lo ajeno; unicidad por consultorio; redactar `/api/ligas/*` en logs de acceso; `Referrer-Policy: no-referrer`; `Cache-Control: no-store` en la API; ids UUID | `usuario_no_ve_pacientes_de_otro_consultorio`, `rls_oculta_filas_sin_filtro_en_el_servicio`, `sin_consultorio_fijado_no_hay_filas`, `token_de_liga_no_aparece_en_logs` |
| Denial of service | Ráfagas de login (argon2 cuesta CPU); bloquear a propósito la cuenta de otro; subidas masivas por liga o formulario público | Límite antes de calcular el hash; bloqueo por correo+IP y techo por IP (también al aceptar invitación); por cuenta solo demora; límite por IP y tamaño máximo en endpoints públicos (archivos: spec 002) | `demasiados_intentos_bloquean_temporalmente`, `bloqueo_de_una_ip_no_bloquea_otra` |
| Elevation of privilege (**escalamiento de rol**) | Asistente llama la API de firma o invitación; endpoint nuevo sin permiso; liga de paciente usada como sesión; inyección SQL | Matriz aplicada en servidor y negar por defecto; la liga no crea sesión y solo sirve para subir; consultas parametrizadas; solo el autor firma su nota; no se puede quitar al último médico; archivos subidos aislados del origen de la app; `quirox_app` sin DDL y sin permiso para cambiar de rol | `asistente_no_puede_firmar_notas`, `asistente_no_puede_invitar`, `todo_endpoint_declara_permiso`, `liga_no_permite_leer_el_expediente` |
| **Robo de sesión** (transversal) | XSS; red insegura; celular perdido; fijación de sesión | Cookie `HttpOnly` + `Secure` + prefijo `__Host-`; HSTS y CSP sin scripts en línea; token nuevo en cada login; en la base solo el hash; expiración por inactividad y máxima; desactivar o cambiar contraseña revoca | `login_correcto_crea_sesion`, `logout_invalida_la_sesion`, `sesion_expirada_se_rechaza`, `desactivar_usuario_cierra_sus_sesiones` |

**Riesgos que quedan:** RLS no protege contra una inyección SQL que ejecute `set_config`; un XSS puede actuar mientras la página está abierta aunque no lea la cookie; sin 2FA (hasta QRX-030, P1) una contraseña robada basta.

**Condición de lanzamiento:** QRX-030 desplegado antes del primer dato real; hasta entonces una contraseña robada permitiría además inscribir el TOTP del atacante.

## Observability
Logs estructurados con `request_id`, `usuario_id`, `consultorio_id`, sin correos, tokens ni cookies. Métricas: logins fallidos, bloqueos, 401/403 y latencia de resolver sesión. Alerta: pico de fallos o `/api/ready` en 503.

## Rollout and rollback
Sin flag: es la base y no hay usuarios todavía. Se prueba en staging con dos consultorios ficticios antes de producción. Rollback: volver a la imagen anterior y `alembic downgrade` mientras no haya datos reales; después, solo migraciones hacia adelante. Nunca se desactiva RLS para resolver un incidente.

Antes del primer usuario real: `/uak-secure` y `security-reviewer` sin hallazgos HIGH.

## Cost
Sin proveedor externo: sesiones y límites viven en el mismo PostgreSQL. El correo de invitaciones no está elegido (`IDEA.md` §7); mientras tanto el médico copia la liga. Costo por 1000 usuarios: no estimado.

## Dependencias nuevas
`argon2-cffi` (QRX-009) y una librería TOTP (QRX-030). `pyproject.toml` y `uv.lock` son de QRX-001 y sus criterios no las incluyen: se piden al dueño y se registran con `uak decision`.

## Tasks
Ya existen en `.uak/TASKS.md`: QRX-007 (tablas y roles de arriba) → QRX-009 (login, permisos, RLS) → QRX-019 (liga del paciente) y QRX-030 (2FA); QRX-010 y QRX-011 consumen el contrato.

Huecos del backlog, para un PR `plan:` aparte:
- QRX-009 no menciona invitaciones ni desactivar usuarios (criterios I1–I8) ni la pantalla de aceptar invitación.
- `/api/ready` (C4) y el `SET LOCAL` por transacción tocan `app/routers/`, su test y `app/db.py`, que son de QRX-001: QRX-009 los pide al dueño o el PR `plan:` los reasigna.
- QRX-010 debe cumplir el aislamiento de `NOTIFY` y QRX-003 la regla de archivos subidos.
- QRX-007 debe incluir `sesiones`, `invitaciones`, `intentos_login`, los roles de base y las políticas RLS.
