# Runbook · Quirox

## Salud
| Ruta | Qué dice |
|---|---|
| `GET /api/health` | El proceso responde |
| `GET /api/ready` | 200 si PostgreSQL contesta; 503 si no |

## Despliegue (Render, `render.yaml`)
Todavía no hay nada desplegado. Lo hace una persona, porque el plan `starter` y la base **cuestan dinero**.
1. Crear una base PostgreSQL 16 y copiar su URL (`postgresql://…` sirve tal cual).
2. Dashboard → New → Blueprint → este repo; llenar `DATABASE_URL` y `ANTHROPIC_API_KEY` (puede ir vacía).
3. Cada push a `main` redespliega; antes corre `alembic upgrade head`.

**Roles (ADR 0003, sin verificar):** no hay documento oficial de Render que confirme que su usuario pueda crear roles. Antes de desplegar, en la base nueva: `select rolname, rolcreaterole, rolbypassrls from pg_roles where rolname = current_user;`

**Pendiente antes de datos reales:** elegir región (Render usa EE. UU. por omisión) y registrarlo en un ADR; separar el rol de la app del rol de migraciones; fijar versiones de imágenes y Actions; limitar el tamaño de las peticiones; `pip-audit`.

**Regresar a una versión:** en el dashboard, "Rollback" al deploy anterior. Si la versión traía migración, primero `alembic downgrade -1`.

## Falla `/api/ready`
1. Revisar que la base esté arriba y que `DATABASE_URL` sea correcta.
2. El log solo dice el tipo de error (nunca la URL ni datos).
