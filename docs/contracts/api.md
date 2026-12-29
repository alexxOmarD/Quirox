# Contrato de la API

Índice y reglas comunes. Los endpoints viven en el plan de cada spec (no se copian aquí para que no diverjan):

| Área | Endpoints | Tareas |
|---|---|---|
| Acceso, usuarios, ligas | `docs/specs/001-acceso/plan.md` §Contracts | QRX-009, 019 |
| Consulta, receta, documentos, consentimiento, IA | `docs/specs/002-expediente-ia/plan.md` §Contracts | QRX-015 a 020 |
| Cargos, pagos, caja, trámites | `docs/specs/003-cobros/plan.md` §Contracts | QRX-021 a 023 |
| Solicitudes y citas | `IDEA.md` §4: `POST /api/solicitudes`, `POST /api/citas` | QRX-012 a 014 |

## Reglas comunes
- Schemas en `app/schemas/`; sus equivalentes en TypeScript, en `web/src/lib/types.ts`. Cambian juntos.
- Usuario y consultorio salen de la sesión. Los cuerpos rechazan campos extra.
- Un recurso de otro consultorio responde 404.
- Dinero: entero en centavos (`*_centavos`), nunca decimal ni texto.
- Fechas con zona (ISO 8601). Ids: UUID.
- `Idempotency-Key` en las escrituras de pagos (spec 003).
- Errores: `{"detail": ...}` de FastAPI. **[propuesta]** Listas con `limite` y `cursor`.
- Eventos de tiempo real: `eventos.md`.

## Base de datos (para quien implemente los servicios)
- Los medicamentos de una receta y las formas de un corte se insertan en la **misma transacción** que su encabezado; después, la base los rechaza (`23001`).
- Fijar el consultorio en **cada** transacción: `SELECT set_config('app.consultorio_id', :id, true)`. Sin eso no hay filas.
- La aplicación debe conectarse con el rol `quirox_app` (ver `docs/adr/0003-aislamiento-por-consultorio.md`); las migraciones, con el dueño de las tablas.
- Antes de saber el consultorio, la aplicación solo puede leer con estas funciones (migración 0002); cada una devuelve a lo más una fila; sin coincidencia, ninguna, salvo `auth_consultorio_por_slug`:

| Función | Para |
|---|---|
| `auth_usuario_por_correo(correo)` | login. Espera el correo ya normalizado (`normalizar_correo`: sin espacios y en minúsculas) e **incluye cuentas inactivas**: quien la llame revisa `activo` |
| `auth_sesion(hash del token, inactividad)` | sesión en cada petición |
| `auth_invitacion(hash del token)` | aceptar una invitación vigente |
| `auth_liga(hash del token)` | liga de documentos vigente |
| `auth_consultorio_por_slug(slug)` | formulario público. Devuelve el id; sin coincidencia da **una fila con NULL**, no cero filas |

- Con el consultorio que devuelvan se llama a `fijar_consultorio` (`app/db.py`) y desde ahí todo pasa por RLS.
- `limpiar_intentos_login()` borra los intentos de más de 7 días; la llama el login.

## Quién está dentro (`GET /api/auth/yo`)
`{id, nombre, rol, consultorio_id, falta_segundo_paso}`, o 401 sin sesión. `falta_segundo_paso` es `true` solo para el médico que todavía no lo activa cuando es obligatorio: hasta entonces las demás rutas le responden 403 y `/api/ws` rechaza la conexión. La web decide con ese campo, nunca con el texto del error.
