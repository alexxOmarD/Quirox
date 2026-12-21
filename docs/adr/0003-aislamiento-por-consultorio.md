# ADR 0003 · Aislamiento por consultorio: filtro en servicios y Row Level Security

- Status: proposed · Date: 2026-12-20 · Decider: Alexis

## Context
`IDEA.md` §9 pide aislamiento a nivel de base de datos y son datos de salud. Una sola base y un solo esquema para todos los consultorios.

## Decision
Dos capas: los servicios filtran por `consultorio_id`, y PostgreSQL aplica RLS como red de seguridad. Cada tabla de negocio tiene `consultorio_id NOT NULL`.

**Roles**
- `quirox_owner`: dueño de las tablas; solo lo usan las migraciones y el comando de alta.
- `quirox_app`: el que usa la aplicación. Sin superusuario, sin `BYPASSRLS`, no es dueño de nada, sin DDL, sin `CREATE` en `public` y sin membresía en los otros roles (una política `TO quirox_auth` también aplica a sus miembros). `/api/ready` comprueba todo, incluido `pg_has_role(current_user, ..., 'MEMBER')`.

**Políticas**, en cada tabla de negocio:
```sql
ALTER TABLE pacientes ENABLE ROW LEVEL SECURITY;
ALTER TABLE pacientes FORCE ROW LEVEL SECURITY;
CREATE POLICY por_consultorio ON pacientes
  USING      (consultorio_id = NULLIF(current_setting('app.consultorio_id', true), '')::uuid)
  WITH CHECK (consultorio_id = NULLIF(current_setting('app.consultorio_id', true), '')::uuid);
```
Sin contexto, la comparación es nula: no hay filas ni escrituras. `consultorios` compara su propio `id`.

**Contexto:** `SELECT set_config('app.consultorio_id', :id, true)` al inicio de **cada** transacción (equivale a `SET LOCAL`). Un `SET` sin `LOCAL` sobrevive en la conexión del pool y se prohíbe. Tras un `commit` hay que volver a fijarlo, así que se hace en el evento de inicio de transacción de la sesión de SQLAlchemy.

**Lo que ocurre antes de saber el consultorio** (login, resolver sesión, invitación, liga, formulario público): funciones `SECURITY DEFINER` estrechas, una por caso, que reciben correo, hash de token o slug y devuelven solo lo mínimo. Su dueño es `quirox_auth` (`NOLOGIN`), con una política `FOR SELECT TO quirox_auth USING (true)` limitada a las tablas que cada función lee, así no se necesita `BYPASSRLS`. Llevan `SET search_path = pg_catalog, public, pg_temp`, se les revoca `EXECUTE` a `PUBLIC` y se concede a `quirox_app`. Después se fija el contexto y todo sigue bajo RLS.

**Integridad**
- Las comprobaciones de llaves foráneas y unicidad no pasan por RLS: las llaves foráneas son compuestas `(consultorio_id, x_id)` y las unicidades incluyen `consultorio_id` (excepciones: correo de usuario y hashes de token).
- Las vistas usan `security_invoker`.

**Pruebas:** el test de aislamiento corre con `quirox_app` contra PostgreSQL real, con dos consultorios, y consulta **sin** el filtro del servicio; si no, el filtro oculta que RLS no está activo. Otro test recorre el catálogo y falla si **cualquier** tabla no tiene RLS forzado y política, salvo la lista explícita (`intentos_login`, `alembic_version`).

## Alternatives
- Solo filtro en servicios: un olvido filtra datos.
- Un esquema o una base por consultorio: migraciones y operación multiplicadas para muy pocos consultorios.

## Consequences
Un `WHERE` olvidado deja de ser una fuga. Cuesta: dos URLs de base (migraciones y aplicación), roles que crear en cada entorno y depurar «cero filas». No protege contra quien pueda ejecutar SQL arbitrario como `quirox_app`, porque puede cambiar la variable. **No verificado:** que el PostgreSQL gestionado de producción permita crear estos roles; QRX-001/QRX-007 deben comprobarlo antes de desplegar. Revertir es una migración que quita políticas, y requiere decisión humana.
