# Runbook · Quirox

## Salud
| Ruta | Qué dice |
|---|---|
| `GET /api/health` | El proceso responde |
| `GET /api/ready` | 200 si PostgreSQL contesta y la cuenta de la app no evade RLS; 503 si no |

## Cuentas de la base (ADR 0003)
| Variable | Cuenta | Para qué |
|---|---|---|
| `DATABASE_URL` | dueño de las tablas | `alembic upgrade head` y datos semilla |
| `APP_DATABASE_URL` | solo miembro de `quirox_app` | atender peticiones |

Después de migrar, una persona crea la cuenta de la app desde `psql`, conectada como dueño:
```sql
CREATE ROLE quirox_web LOGIN IN ROLE quirox_app;
\password quirox_web
```
`\password` pide la contraseña sin dejarla en el historial. Si `APP_DATABASE_URL` falta o apunta al dueño, la app funciona pero `/api/ready` da 503: no se usa con datos reales.

**Datos semilla:** los escribe el dueño. Con `APP_DATABASE_URL` definida, hay que apuntarla al dueño solo en ese comando, por ejemplo `APP_DATABASE_URL=postgresql:///quirox uv run python -m app.fixtures`.

## Acceso
- `ORIGEN_APP` es la dirección exacta de la app (`https://…`, sin diagonal final). Si está mal, toda escritura responde 403 «origen no permitido».
- `SALTOS_PROXY` es cuántos proxies propios hay delante. Con 0 detrás de un proxy, todos los usuarios comparten el límite por IP. Con uno de más, el cliente puede inventar su IP. El valor para Render está **sin verificar**.
- **uvicorn debe arrancar con `--no-proxy-headers`.** Por omisión confía en el `X-Forwarded-For` que llega desde `127.0.0.1` (o de `FORWARDED_ALLOW_IPS`) y cambia la IP antes que la app: comprobado, 12 de 12 intentos con IP inventada pasaron un límite de 8; con la opción se frenan. **Pendiente:** el `CMD` del `Dockerfile` todavía no la lleva.
- En desarrollo `ORIGEN_APP` vale `http://localhost:5173`. Con los puertos del kit es `http://localhost:<UAK_PORT + 1>`; al abrir la app compilada desde la API, `http://localhost:<UAK_PORT>`. `127.0.0.1` y `localhost` son orígenes distintos.
- Límites y vigencias: `LOGIN_*`, `SESION_*` y `CONTRASENA_MINIMA`, con sus valores en `app/config.py`.
- «Demasiados intentos» se quita solo a los 15 min. `intentos_login` solo crece; falta definir cada cuánto se limpia.
- Cerrar todas las sesiones de una persona, como dueño de la base y dentro de una transacción:
  `SELECT set_config('app.consultorio_id', '<consultorio>', true); UPDATE sesiones SET revocada_en = now() WHERE usuario_id = '<usuario>' AND revocada_en IS NULL;`

## Despliegue (Render, `render.yaml`)
Todavía no hay nada desplegado. Lo hace una persona, porque el plan `starter` y la base **cuestan dinero**.
1. Crear una base PostgreSQL 16 y copiar su URL (`postgresql://…` sirve tal cual).
2. Dashboard → New → Blueprint → este repo; llenar `DATABASE_URL` y `ANTHROPIC_API_KEY` (puede ir vacía). Agregar a mano `APP_DATABASE_URL`, `ORIGEN_APP` y `SALTOS_PROXY`, que `render.yaml` todavía no pide.
3. Cada push a `main` redespliega; antes corre `alembic upgrade head`.

**Roles (ADR 0003, sin verificar):** no hay documento oficial de Render que confirme que su usuario pueda crear roles. Antes de desplegar, en la base nueva: `select rolname, rolcreaterole, rolbypassrls from pg_roles where rolname = current_user;`

**Pendiente antes de datos reales:** elegir región (Render usa EE. UU. por omisión) y registrarlo en un ADR; fijar versiones de imágenes y Actions; limitar el tamaño de las peticiones; `pip-audit`.

**Regresar a una versión:** en el dashboard, "Rollback" al deploy anterior. Si la versión traía migración, primero `alembic downgrade -1`.

## Falla `/api/ready`
1. Revisar que la base esté arriba y que `DATABASE_URL` sea correcta.
2. Si el log dice «evade RLS», `APP_DATABASE_URL` falta o usa una cuenta con privilegios (ver «Cuentas de la base»).
3. El log solo dice el tipo de error (nunca la URL ni datos).
