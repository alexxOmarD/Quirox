# ADR 0001 · Stack de Quirox

- **Estado:** aceptado (QRX-001, 2026-12-20)

## Contexto
Producto real para un consultorio: datos de salud, dinero en centavos, agenda sin empalmes, tiempo real y uso desde el celular. Equipo de 2 personas.

## Decisión
| Pieza | Elección | Por qué |
|---|---|---|
| Backend | Python 3.12 (uv), FastAPI, Pydantic | Validación en el borde, WebSocket integrado, contratos OpenAPI |
| Datos | PostgreSQL 16, SQLAlchemy 2, Alembic, psycopg 3 | Restricciones de exclusión (`btree_gist`) y aislamiento en la base |
| Frontend | Vite, React, TypeScript, Tailwind v4, `vite-plugin-pwa` | PWA instalable sin app nativa |
| Contraseñas | `argon2-cffi` | La pide el ADR 0002 (QRX-002) |
| PDF | `xhtml2pdf` | Sin librerías del sistema: igual en macOS, CI y Docker. BSD-3/Apache-2.0 |
| IA | SDK `anthropic`, siempre detrás de una interfaz con captura manual de respaldo | La IA solo propone borradores |
| Lint | ESLint (se quitó el `oxlint` de la plantilla) y `ruff` | Un solo linter por lenguaje |
| Despliegue | Una imagen Docker: FastAPI sirve `/api` y `web/dist` (Blueprint de Render) | Un solo proceso y un solo dominio |

## Consecuencias
- **TypeScript fijo en `~6.0`:** la plantilla trae 7.0 y `typescript-eslint` 8.76 solo acepta `<6.1`. Subir cuando lo soporte.
- **`xhtml2pdf` soporta un CSS limitado** (sin flex ni grid): las plantillas usan tablas. Si no alcanza para la receta, se revisa WeasyPrint, que requiere Pango.
- **`httpx2`** es dependencia de desarrollo directa: la usa `TestClient`.
- Sin ORM asíncrono: endpoints síncronos, más simples de probar.
- Las migraciones corren antes de cada despliegue (`preDeployCommand`).
- Licencias y auditoría (`pip-audit`, `npm audit`) quedan por revisar antes del lanzamiento (`/uak-secure`).

## Descartado
WeasyPrint (librerías del sistema), SQLite para pruebas (no tiene las restricciones usadas en producción), Next.js (no se necesita SSR para una app tras inicio de sesión).
