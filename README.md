# Quirox

Consultorio y quirófano, unidos en un solo lugar. Ver [IDEA.md](IDEA.md).

## Requisitos
[uv](https://docs.astral.sh/uv/), Node 22 o 24, y PostgreSQL 16 (Docker o local).

## Arrancar
```bash
uv sync
npm --prefix web ci
```
**Con Docker** (no necesita `.env`; crea también `quirox_test`):
```bash
docker compose up -d db
```
**Sin Docker:**
```bash
createdb quirox && createdb quirox_test
cp .env.example .env    # DATABASE_URL=postgresql+psycopg:///quirox
```
Luego, en dos terminales:
```bash
uv run alembic upgrade head && uv run uvicorn app.main:app --reload --port 8000
```
```bash
npm --prefix web run dev
```

## Probar
```bash
uv run ruff check app migrations && uv run pytest && npm --prefix web run lint && npm --prefix web run build
```
Los tests usan `DATABASE_URL` si está en el entorno; si no, `quirox_test` (Docker o local).

## Dónde va cada cosa
- Endpoint: `app/routers/<f>.py` con `router`; se monta solo.
- Modelo: `app/models/<f>.py` sobre `app.db.Base`; se importa solo. Migración: `uv run alembic revision --autogenerate -m "…"`.
- Pantalla: `web/src/features/<f>/index.tsx` con `export default`.

Arquitectura: [ADR 0001](docs/adr/0001-stack.md) · operación: [runbook](docs/runbook.md).
