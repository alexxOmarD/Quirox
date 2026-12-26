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

**Datos semilla (ficticios):** `uv run python -m app.fixtures` siempre escribe en la base de `DATABASE_URL`, con la cuenta dueña. **Nunca correrlo con la URL de producción:** cargaría ahí el caso de demostración.

## Acceso
- `ORIGEN_APP` es la dirección exacta de la app (`https://…`, sin diagonal final). Si está mal, toda escritura responde 403 «origen no permitido».
- `SALTOS_PROXY` es cuántos proxies propios hay delante. Con 0 detrás de un proxy, todos los usuarios comparten el límite por IP. Con uno de más, el cliente puede inventar su IP. El valor para Render está **sin verificar**: se comprueba en el primer despliegue (ver «Comprobar `SALTOS_PROXY`»).
- **uvicorn debe arrancar con `--no-proxy-headers`**, como en el `Dockerfile`; una prueba lo comprueba con ese mismo comando. Por omisión confía en el `X-Forwarded-For` que llega desde `127.0.0.1` (o de `FORWARDED_ALLOW_IPS`) y cambia la IP antes que la app: comprobado, 12 de 12 intentos con IP inventada pasaron un límite de 8; con la opción se frenan.
- En desarrollo `ORIGEN_APP` vale `http://localhost:5173`. Con los puertos del kit es `http://localhost:<UAK_PORT + 1>`; al abrir la app compilada desde la API, `http://localhost:<UAK_PORT>`. `127.0.0.1` y `localhost` son orígenes distintos.
- Límites y vigencias: `LOGIN_*`, `SESION_*` y `CONTRASENA_MINIMA`, con sus valores en `app/config.py`.
- `CONTRASENAS_SIMULTANEAS` (4): contraseñas que cada proceso calcula a la vez, unos 64 MB cada una; las demás esperan. Con 100 logins simultáneos el proceso llegó a 369 MB (en una Mac, no en Render). Bajarla si la memoria no alcanza.
- «Demasiados intentos» se quita solo a los 15 min. Cada login correcto borra los intentos de más de 7 días; si el log dice «no se pudieron limpiar los intentos», nadie queda fuera, pero hay que revisar la base.
- Cerrar todas las sesiones de una persona sin cambiar su contraseña, como dueño de la base y dentro de una transacción:
  `SELECT set_config('app.consultorio_id', '<consultorio>', true); UPDATE sesiones SET revocada_en = now() WHERE usuario_id = '<usuario>' AND revocada_en IS NULL;`

## Despliegue (Render, `render.yaml`)
Todavía no hay nada desplegado. Lo hace una persona, porque el plan `starter` y la base **cuestan dinero**.
1. Crear una base PostgreSQL 16 y copiar su URL (`postgresql://…` sirve tal cual).
2. Dashboard → New → Blueprint → este repo. Llenar `DATABASE_URL` y, si ya se conoce, `ORIGEN_APP`; `SALTOS_PROXY` en `1` y `ANTHROPIC_API_KEY` puede ir vacía. `APP_DATABASE_URL` se deja vacía: su cuenta necesita el rol `quirox_app`, que crea la primera migración. Hasta el paso 3 la app responde 503.
3. Crear la cuenta de la app (ver «Cuentas de la base»), llenar `APP_DATABASE_URL` y `ORIGEN_APP`, y redesplegar. `GET /api/ready` debe responder 200.
4. Comprobar `SALTOS_PROXY`.
5. Crear al primer médico desde la shell del servicio, donde ya están las variables: `.venv/bin/python -m app.operador alta` (ver `docs/operador.md`).

Cada push a `main` redespliega; antes corre `alembic upgrade head`.

**Sin verificar en Render:** que acepte variables vacías al crear el Blueprint, que pida las que se agreguen después a `render.yaml` (si no, se agregan a mano) y que el plan contratado dé una shell interactiva.

### Comprobar `SALTOS_PROXY`
Se hace en el primer despliegue y cada vez que cambie lo que hay delante (dominio, CDN).
1. Desde una computadora cuya IP pública se conozca, intentar entrar con un correo que no exista y una IP inventada, repetida para detectar hasta cuatro saltos de más:
   ```bash
   curl -s -o /dev/null -w '%{http_code}\n' https://<app>/api/auth/login -H 'Origin: https://<app>' -H 'Content-Type: application/json' -H 'X-Forwarded-For: 203.0.113.9, 203.0.113.9, 203.0.113.9, 203.0.113.9' -d '{"correo":"nadie@ejemplo.test","contrasena":"no-es-una-clave"}'
   ```
   Debe responder 401. Si responde 403, `ORIGEN_APP` está mal.
2. Como dueño de la base: `SELECT ip FROM intentos_login ORDER BY creado_en DESC LIMIT 1;`

| Aparece | Qué significa |
|---|---|
| Tu IP pública (si es IPv6, solo su primera mitad) | Está bien |
| `203.0.113.9` | Sobra al menos un salto: **cualquiera puede inventar su IP**. Bajar el valor |
| Otra IP, la misma desde redes distintas | Falta al menos un salto: todos comparten el límite. Subir el valor de uno en uno |

Después de cada cambio, redesplegar y repetir.

**Roles (ADR 0003, sin verificar):** no hay documento oficial de Render que confirme que su usuario pueda crear roles. Antes de desplegar, en la base nueva: `select rolname, rolcreaterole, rolbypassrls from pg_roles where rolname = current_user;`

**Pendiente antes de datos reales:** elegir región (Render usa EE. UU. por omisión) y registrarlo en un ADR; fijar versiones de imágenes y Actions; limitar el tamaño de las peticiones; `pip-audit`.

**Regresar a una versión:** en el dashboard, "Rollback" al deploy anterior. Si la versión traía migración, primero `alembic downgrade -1`.

## Falla `/api/ready`
1. Revisar que la base esté arriba y que `DATABASE_URL` sea correcta.
2. Si el log dice «evade RLS», `APP_DATABASE_URL` falta o usa una cuenta con privilegios (ver «Cuentas de la base»).
3. El log solo dice el tipo de error (nunca la URL ni datos).
