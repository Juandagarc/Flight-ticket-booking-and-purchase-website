# Flight · Sistema de gestión de compra y reserva de tiquetes aéreos en línea

Proyecto del Laboratorio de Software 2026-02 · Universidad Tecnológica de Pereira.
Equipo: Juan David García Arce, Juan David Cortés, Diego Alejandro Ascencio. Docente y cliente: Cesar Augusto Jaramillo.

Estado: **las cuatro iteraciones construidas y probadas (HU-001 a HU-033)**. El detalle de cada una y de cómo se probó cada criterio de aceptación está en [`docs/iteracion-1.md`](docs/iteracion-1.md), [`docs/iteracion-2.md`](docs/iteracion-2.md), [`docs/iteracion-3.md`](docs/iteracion-3.md) y [`docs/iteracion-4.md`](docs/iteracion-4.md).

## Stack (Anexo B de los requisitos)

| Parte | Tecnología |
| --- | --- |
| Monorepo | Turborepo + pnpm workspaces |
| API | FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL 16 (`apps/api`) |
| Web | Next.js 15 (App Router) · TypeScript · Tailwind CSS 4 (`apps/web`) |
| Pruebas | pytest (API), Vitest (web), Playwright (extremo a extremo) |
| Entrega | Docker por aplicación · `docker-compose.yml` · GitHub Actions |

```
apps/
  api/   FastAPI: routers por módulo, reglas en app/services, migraciones Alembic, pruebas por HU
  web/   Next.js: páginas por pantalla de la maqueta, acciones de servidor, pruebas unitarias y e2e
docs/    Documentación de la iteración
```

## Arranque rápido con Docker

```bash
cp .env.example .env        # cambia ROOT_PASSWORD y JWT_SECRET
docker compose up --build
```

- Web: http://localhost:3000
- API y documentación interactiva: http://localhost:8000/docs
- Usuario root: `root` con la contraseña de `ROOT_PASSWORD` (se aplica la primera vez que arranca la API).

## Datos de prueba

Con Docker se cargan solos la primera vez (variable `DATOS_DEMO=1`). En desarrollo local:

```bash
cd apps/api
uv run python -m app.datos_demo              # carga si la base está vacía
uv run python -m app.datos_demo --reiniciar  # borra todo y vuelve a cargar
```

| Rol | Usuario | Contraseña |
| --- | --- | --- |
| Root | `root` | la de `ROOT_PASSWORD` (`Root2026` si no está definida) |
| Administrador | `admin` | `Admin2026` |
| Cliente con historial | `ana.lopez` | `Cliente2026` |
| Cliente nuevo, sin saldo | `carlos.ruiz` | `Cliente2026` |

Se crean 20 vuelos nacionales e internacionales, que quedan publicados en Noticias; dos tienen
promoción, uno ya salió (vuelos realizados) y dos están cancelados (uno ordinario y otro por fuerza
mayor). `ana.lopez` está suscrita a noticias, tiene búsquedas, $10.000.000 cargados en el monedero,
dos tarjetas, dos conversaciones con la administración (una respondida) y reservas en todos los estados:

- compra de ida y vuelta con un menor, con el check-in de la ida hecho y una silla cambiada;
- compra a San Andrés cuyo vuelo se canceló por huelga, pendiente de escoger reembolso o reprogramación;
- compra internacional;
- compra cancelada con reembolso;
- reserva cancelada;
- reserva vencida;
- dos reservas en el carrito;
- una compra en un vuelo que sale 50 minutos después de la carga, que ya no se puede cancelar.

`carlos.ruiz` no tiene saldo, así que sirve para mostrar el rechazo por saldo insuficiente.

## Desarrollo local

Requisitos: Node 22 con pnpm 10, Python 3.13 con [uv](https://docs.astral.sh/uv/) y un PostgreSQL 16.

```bash
pnpm install
cd apps/api && uv sync && cp .env.example .env && cd ../..
cp apps/web/.env.example apps/web/.env.local
pnpm dev                    # API en :8000 (aplica migraciones) y web en :3000
```

## Pruebas

```bash
pnpm test                   # pytest de la API y Vitest de la web (vía Turborepo)
pnpm lint && pnpm typecheck

# Extremo a extremo: levanta la API y la web y recorre las 33 historias en Chromium.
createdb tiquetes_e2e
pnpm --filter @tiquetes/web build
pnpm --filter @tiquetes/web e2e
```

La API se prueba contra un PostgreSQL real: `TEST_DATABASE_URL` (por defecto
`postgresql+psycopg://postgres:postgres@localhost:5432/tiquetes_test`) indica el servidor; la base de pruebas se
recrea en cada corrida. Las pruebas e2e usan `E2E_DATABASE_URL` (por defecto la base `tiquetes_e2e`).

## Base de datos

La migración `0001` ejecuta tal cual el script SQL del documento «Modelo entidad-relación» (32 tablas, restricciones,
400 sillas, causales de fuerza mayor y el usuario root). La `0002` carga el catálogo de 37 ciudades y la secuencia
del código de vuelo.

```bash
cd apps/api && uv run alembic upgrade head
```
