# Runbook · Quirox

## Salud
| Ruta | Qué dice |
|---|---|
| `GET /api/health` | El proceso responde |
| `GET /api/ready` | 200 si PostgreSQL contesta y la cuenta de la app no evade RLS; 503 si no |

## Cuentas de la base (ADR 0003)
| Variable | Cuenta | Para qué |
|---|---|---|
| `DATABASE_URL` | dueño de las tablas | `alembic upgrade head`, `app.operador alta` y datos semilla |
| `APP_DATABASE_URL` | solo miembro de `quirox_app` | atender peticiones y `app.operador contrasena` |

Después de migrar, una persona crea la cuenta de la app desde `psql`, conectada como dueño:
```sql
CREATE ROLE quirox_web LOGIN IN ROLE quirox_app;
\password quirox_web
```
`\password` pide la contraseña sin dejarla en el historial. Si `APP_DATABASE_URL` falta o apunta al dueño, la app no atiende nada que use la base: responde 503, igual que `/api/ready`.

**Primer médico y contraseñas olvidadas:** `docs/operador.md`.

**Datos semilla (ficticios):** `uv run python -m app.fixtures` escribe en la base de `DATABASE_URL`, con la cuenta dueña. Muestra el servidor y la base, y solo sigue si escribes el nombre de la base; sin terminal se confirma con `--base NOMBRE`. **Nunca correrlo con la URL de producción:** cargaría ahí el caso de demostración. Si la base de producción se llama igual que la de desarrollo, lo único que las distingue es el servidor: léelo antes de confirmar.

## Acceso
- `ORIGEN_APP` es la dirección exacta de la app (`https://…`, sin diagonal final). Si está mal, toda escritura responde 403 «origen no permitido».
- `SALTOS_PROXY` es cuántos proxies propios hay delante. Con 0 detrás de un proxy, todos los usuarios comparten el límite por IP. Con uno de más, el cliente puede inventar su IP. El valor para Render está **sin verificar**: se comprueba en el primer despliegue (ver «Comprobar `SALTOS_PROXY`»).
- **uvicorn debe arrancar con `--no-proxy-headers`**, como en el `Dockerfile`; una prueba lo comprueba con ese mismo comando. Por omisión confía en el `X-Forwarded-For` que llega desde `127.0.0.1` (o de `FORWARDED_ALLOW_IPS`) y cambia la IP antes que la app: comprobado, 12 de 12 intentos con IP inventada pasaron un límite de 8; con la opción se frenan.
- En desarrollo `ORIGEN_APP` vale `http://localhost:5173`. Con los puertos del kit es `http://localhost:<UAK_PORT + 1>`; al abrir la app compilada desde la API, `http://localhost:<UAK_PORT>`. `127.0.0.1` y `localhost` son orígenes distintos.
- Límites y vigencias: `LOGIN_*`, `SESION_*` y `CONTRASENA_MINIMA`, con sus valores en `app/config.py`.
- `CONTRASENAS_SIMULTANEAS` (4): contraseñas que cada proceso calcula a la vez, unos 64 MB cada una; las demás esperan. El máximo es 16. Con 100 logins simultáneos el proceso llegó a 369 MB (en una Mac, no en Render). Bajarla si la memoria no alcanza.
- «Demasiados intentos» se quita solo a los 15 min. Cada login correcto borra los intentos de más de 7 días; si el log dice «no se pudieron limpiar los intentos», nadie queda fuera. Una vez suelta no importa: otra operación tenía esas filas y la limpieza no la esperó. Si se repite, hay que revisar la base.
- Cerrar todas las sesiones de una persona sin cambiar su contraseña, como dueño de la base y dentro de una transacción:
  `SELECT set_config('app.consultorio_id', '<consultorio>', true); UPDATE sesiones SET revocada_en = now() WHERE usuario_id = '<usuario>' AND revocada_en IS NULL;`

## Avisos al teléfono
- **Encenderlos:** una persona crea la llave en su terminal y la guarda como `VAPID_LLAVE_PRIVADA` en el servicio (en Render se agrega a mano). Es un secreto: no va al repo ni a un chat.
  ```bash
  python -c "import base64,secrets;print(base64.urlsafe_b64encode(secrets.token_bytes(32)).decode())"
  ```
- Sin llave, o si está mal escrita (queda en el log), la app funciona igual y lo nuevo se ve en Pendientes.
- **Si se cambia la llave,** los avisos dejan de llegar a cada aparato hasta que su dueño vuelve a abrir Quirox.
- `ORIGEN_APP` es también el contacto que ven los proveedores. Los avisos necesitan `https`; en desarrollo sirve `localhost`.
- El servidor debe poder salir a `fcm.googleapis.com`, `updates.push.services.mozilla.com`, `*.push.apple.com` y `*.notify.windows.com`. Es una lista cerrada en `app/services/push.py`: un navegador con otro servicio recibe 422.
- **iPhone y iPad:** desde iOS 16.4 y solo con la app agregada a la pantalla de inicio.
- **No llegan:** buscar en el log «el proveedor de avisos respondió». 404 y 410 borran la suscripción solos; 401 o 403 apuntan a la llave o a `ORIGEN_APP`.
- Salir, desactivar a la persona o cambiar su contraseña borra las suscripciones de esas sesiones. Una sesión vencida por inactividad sigue recibiendo avisos, que no llevan datos del paciente, hasta que termina su vida máxima (`SESION_VIDA_DIAS`). «Cerrar sesión» los apaga en el navegador aunque la sesión ya estuviera vencida.

## Despliegue (Render, `render.yaml`)
Todavía no hay nada desplegado. Lo hace una persona, porque el plan `starter` y la base **cuestan dinero**.

**Antes de los pasos, en la base nueva** (ADR 0003): ningún documento oficial de Render confirma que su usuario pueda crear roles, y la primera migración lo necesita. Conectado con la URL que entrega Render:
```sql
SELECT rolname, rolsuper, rolcreaterole, rolbypassrls FROM pg_roles WHERE rolname = current_user;
```
Se espera `rolcreaterole = t` (o `rolsuper = t`). Si las dos salen en `f`, la migración fallará: no seguir, y buscar otro proveedor o pedirle a Render que cree los roles. `rolbypassrls` puede salir en `t` o `f`: esa cuenta es la dueña y la app no atiende con ella.

1. Crear una base PostgreSQL 16 y copiar su URL (`postgresql://…` sirve tal cual). Si la contraseña se cambia a mano, sus símbolos van codificados (`@` es `%40`); si no, la app no arranca y dice qué variable corregir.
2. Dashboard → New → Blueprint → este repo. Llenar `DATABASE_URL` y, si ya se conoce, `ORIGEN_APP`; `SALTOS_PROXY` en `1` y `ANTHROPIC_API_KEY` puede ir vacía. `APP_DATABASE_URL` se deja vacía: su cuenta necesita el rol `quirox_app`, que crea la primera migración. Hasta el paso 3 la app responde 503.
3. Crear la cuenta de la app (ver «Cuentas de la base»), llenar `APP_DATABASE_URL` y `ORIGEN_APP`, y redesplegar. `GET /api/ready` debe responder 200.
4. Comprobar `SALTOS_PROXY`.
5. Crear al primer médico desde la shell del servicio, donde ya están las variables: `.venv/bin/python -m app.operador alta` (ver `docs/operador.md`).

Cada push a `main` redespliega; antes corre `alembic upgrade head`.

**Sin verificar en Render:** que acepte variables vacías al crear el Blueprint, que pida las que se agreguen después a `render.yaml` (si no, se agregan a mano) y que el plan contratado dé una shell interactiva.

### Comprobar `SALTOS_PROXY`
Se hace en el primer despliegue y **antes** de poner un dominio o un CDN en uso. Se empieza en `1` y se sube de uno en uno; nunca se prueba primero un valor alto, porque con uno de más cualquiera puede inventar su IP.

1. Desde una computadora cuya IP pública se conozca, intentar entrar con un correo que no exista y una IP inventada, repetida para detectar hasta cuatro saltos de más. En cada intento, cambiar el número del correo:
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' https://<app>/api/auth/login -H 'Origin: https://<app>' -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.9, 203.0.113.9, 203.0.113.9, 203.0.113.9' -d '{"correo":"saltos-1@ejemplo.test","contrasena":"no-es-una-clave"}'
   ```

   | Responde | Qué hacer |
   |---|---|
   | 401 | Seguir con el paso 2 |
   | 403 | `ORIGEN_APP` está mal: el `Origin` del comando debe ser ese valor |
   | 429 | Demasiados intentos; **no se anotó la IP de este**, así que el paso 2 mostraría uno anterior. Esperar 15 min y repetir con otro número de correo |

2. Como dueño de la base, buscar ese mismo intento (con el mismo correo):
   ```sql
   SELECT ip, creado_en FROM intentos_login
   WHERE correo_hash = encode(sha256('saltos-1@ejemplo.test'), 'hex')
   ORDER BY creado_en DESC LIMIT 1;
   ```
   Si no hay filas, el intento no llegó a esta base.

| Aparece | Qué significa |
|---|---|
| Tu IP pública (si es IPv6, solo su primera mitad) | Está bien |
| `203.0.113.9` | Sobra al menos un salto: **cualquiera puede inventar su IP**. Bajar el valor de inmediato |
| Otra IP, la misma desde redes distintas | Falta al menos un salto: todos comparten el límite. Subir el valor en uno |

Después de cada cambio, redesplegar y repetir.

**Con un CDN o un dominio propio** la app puede tener varias direcciones públicas, y no todas pasan por los mismos proxies. Quien entre por `https://<servicio>.onrender.com` se salta el CDN: tiene un salto menos y podría inventar su IP. Por eso, antes de abrirla al público:
1. Repetir la comprobación en **cada** dirección pública. Todas deben mostrar tu IP con el mismo valor.
2. Cerrar la de `onrender.com` (en Render, ajustes del servicio, sección de dominios; **sin verificar**) y comprobar que ya no responde. Si no se puede cerrar, dejar el valor que le corresponde a ella, que es el menor: quienes entren por el CDN compartirán el límite, pero nadie podrá inventar su IP.

**Pendiente antes de datos reales:** elegir región (Render usa EE. UU. por omisión) y registrarlo en un ADR; fijar versiones de imágenes y Actions; limitar el tamaño de las peticiones; `pip-audit`.

**Regresar a una versión:** en el dashboard, "Rollback" al deploy anterior. Si la versión traía migración, primero `alembic downgrade -1`.

## Falla `/api/ready`
1. Revisar que la base esté arriba y que `DATABASE_URL` sea correcta.
2. Si el log dice «evade RLS», `APP_DATABASE_URL` falta o usa una cuenta con privilegios (ver «Cuentas de la base»).
3. El log solo dice el tipo de error (nunca la URL ni datos).

## Prueba del caso de referencia (QRX-025)
Recorre la colecistectomía de IDEA.md §3 con una paciente ficticia de AXA, en dos navegadores (celular y computadora). Crea su propio consultorio en la base de pruebas y levanta su servidor en `UAK_PORT`. Sin secretos: las contraseñas se generan en cada corrida y solo viven en memoria.

**Requisitos (una vez):**
```bash
npm --prefix web ci && npm --prefix web run build
uv run playwright install chromium
```
Sin `web/dist` o sin Chromium, la prueba se salta con su razón; no cuenta como aprobada.

**Correrla:**
```bash
DATABASE_URL=postgresql+psycopg://USUARIO:CLAVE@localhost:5432/quirox_test UAK_PORT=8350 \
  uv run pytest -q app/tests/test_caso_referencia.py
```
- `DATABASE_URL` (con la cuenta de tu entorno, nunca escrita aquí) debe terminar en `_test` (lo exige `app/tests/conftest.py`). La base debe estar migrada: la prueba aplica `alembic upgrade head` como dueña.
- El servidor escucha en `127.0.0.1:$UAK_PORT`. Su pid se cierra al terminar la prueba.
- Los envíos públicos y los logins cuentan por IP, y toda corrida llega desde `127.0.0.1`. Antes de empezar, la prueba borra los contadores de esa IP en `intentos_login` de la base de pruebas. No corras esta prueba contra una base con datos reales.

**Lo que no cubre todavía:**
- El paso 3 se hace con captura manual de la nota (modo degradado de IDEA.md §4); el dictado con IA se prueba en `test_dictado.py`.
- El paso 5 simula el veredicto «limpio» del escaneo en los archivos del consultorio de prueba: el motor de escaneo aún no está elegido (ADR 0004). Hasta entonces ningún archivo real se puede extraer ni descargar.
- La extracción con IA no se prueba aquí; la póliza y la constancia se capturan a mano.

**Si falla:**
| Mensaje | Qué hacer |
|---|---|
| `falta web/dist` | Correr el build del frontend |
| `no hay Chromium para Playwright` | `uv run playwright install chromium` |
| `el servidor no respondió a /api/health` | Revisar que `UAK_PORT` esté libre y el servidor arranque (`uvicorn app.main:app --no-proxy-headers`) |
| `respondió 409: el archivo no está limpio` | El escaneo simulado no corrió: revisar el paso 5 de `e2e/caso.py` |
| `respondió 429` | Esperar 15 min o correr de nuevo: la limpieza de contadores no alcanzó |
