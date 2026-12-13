# FinTrack

**Controla tu dinero, construye tu futuro.**

FinTrack es una plataforma de finanzas personales orientada a Colombia. Incluye una API FastAPI, una aplicación Flutter para web/Android/iOS/Windows y SQLite para desarrollo o PostgreSQL para despliegue.

## Funcionalidades

- JWT, sesiones, verificación de correo, recuperación, Google OAuth opcional, 2FA TOTP y biometría.
- Cuentas colombianas, saldos, transferencias, transacciones, categorías, filtros, tags, recurrentes, adjuntos y splits.
- Dashboard con patrimonio, ingresos, gastos, deuda, ahorro, capacidad de ahorro, evolución mensual y categorías.
- Presupuestos, regla 50/30/20, metas, aportes, deudas, pagos, suscripciones y recordatorios.
- Importación CSV/XLSX/PDF, OCR de recibos con revisión, reportes y sincronización offline idempotente.
- Asistente financiero verificable, OpenAI opcional, notificaciones persistentes y FCM HTTP v1 opcional.

## Arquitectura y lógica

```text
Flutter (web / Android / iOS / Windows)
        │ Dio + JWT + cola offline
        ▼
FastAPI /api/v1 ── SQLAlchemy ── SQLite o PostgreSQL
        ├── Redis opcional: rate limiting y caché
        ├── storage/: recibos, adjuntos y fotos
        └── OpenAI / Google / SMTP / FCM opcionales
```

El backend valida que cada recurso pertenezca al usuario, actualiza saldos dentro de transacciones, registra auditoría y evita duplicados mediante idempotencia. El frontend cachea el dashboard y encola operaciones sin conexión.

Consulta [docs/architecture.md](docs/architecture.md), [docs/database.md](docs/database.md), [docs/api.md](docs/api.md) y [docs/diagrams.md](docs/diagrams.md).

## Inicio rápido con Docker

```powershell
Copy-Item .env.example .env
docker compose up --build
```

- API: <http://localhost:8000>
- Swagger/OpenAPI: <http://localhost:8000/docs>
- PostgreSQL: `localhost:5432`
- Redis: `localhost:6379`

En otra terminal:

```powershell
python scripts/seed_demo.py
```

Demo: `demo@fintrack.app` / `Demo1234!`.

## Inicio rápido sin Docker

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r backend/requirements.txt
$env:DATABASE_URL = "sqlite:///./backend/fintrack.db"
$env:PYTHONPATH = "backend"
python scripts/seed_demo.py
python -m uvicorn app.main:app --app-dir backend --reload --port 8000
```

Para Flutter: `cd frontend; flutter pub get; flutter run -d chrome`.

## Pruebas y evidencia

### API y lógica

```powershell
$env:PYTHONPATH = "backend"
python -m pytest -q tests
```

Resultado local verificado: **23 passed**.

### E2E smoke

Con API y frontend levantados: `./scripts/e2e_smoke.ps1`.

Valida frontend, health, login demo y dashboard. Para CI existe `python scripts/e2e_smoke.py`, que prueba el mismo flujo contra la API sin navegador; con `CHECK_WEB=1` valida también Flutter Web.

### k6

```powershell
k6 run k6/api-smoke.js
```

Comprueba health, login y dashboard bajo carga con error menor al 1% y p95 menor a 1 segundo. Variables: `BASE_URL`, `VUS`, `DURATION`, `DEMO_EMAIL` y `DEMO_PASSWORD`.

### Flutter

```powershell
cd frontend
flutter analyze
flutter test
flutter build web
flutter build apk --debug
```

La evidencia resumida está en [docs/evidence/verification.md](docs/evidence/verification.md).

## GitHub Actions

[ci.yml](.github/workflows/ci.yml) se ejecuta en cada push y pull request: pytest, migraciones, smoke E2E, k6 con thresholds, análisis/tests/builds Flutter, Docker build y artifacts de logs.

## Documentación

- [Manual](docs/user-manual.md) · [Operación](docs/operations.md) · [Requisitos](docs/requirements.md)
- [Datos](docs/data-dictionary.md) · [Seguridad](SECURITY.md) · [Contribución](CONTRIBUTING.md)
- [Tareas](TASKS.md) · [Roadmap](ROADMAP.md)

El dataset demo es ficticio. Configura secretos, SMTP, Google, OpenAI y FCM mediante variables de entorno antes de producción.
