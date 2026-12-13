# Evidencia de verificación

Esta carpeta contiene la evidencia reproducible de las pruebas de FinTrack.

## Lógica y API

Comando:

```powershell
$env:PYTHONPATH = "backend"
python -m pytest -q tests
```

Resultado local registrado:

```text
23 passed, 1 warning
```

Las pruebas cubren aislamiento por usuario, saldos, transferencias, presupuestos,
metas, deudas, suscripciones, transacciones recurrentes, adjuntos, splits,
clasificación automática, sincronización idempotente, importación XLSX y OCR.

## E2E smoke

Con la API y el frontend levantados:

```powershell
./scripts/e2e_smoke.ps1
```

Valida el recorrido frontend disponible + health API + login demo + dashboard.
Para CI existe también `python scripts/e2e_smoke.py`, que ejecuta el flujo contra
la API sin depender de un navegador; con `CHECK_WEB=1` valida además el HTML
servido por Flutter Web.

Resultado local:

```text
E2E smoke passed: frontend + health + login + dashboard
```

## k6

Con la API levantada y k6 instalado:

```powershell
k6 run k6/api-smoke.js
```

El escenario comprueba health, login y dashboard, con umbrales de error menor al
1% y p95 menor a 1 segundo. Se pueden cambiar `BASE_URL`, `VUS`, `DURATION`,
`DEMO_EMAIL` y `DEMO_PASSWORD` mediante variables de entorno.

Resultado local con 1 VU durante 5 segundos:

```text
checks_succeeded: 100.00% (25/25)
http_req_failed: 0.00%
p(95): 109.14ms
```

## GitHub Actions

El workflow [ci.yml](../../.github/workflows/ci.yml) ejecuta:

- pruebas API y de lógica con pytest;
- migraciones Alembic sobre SQLite;
- análisis y pruebas Flutter;
- build web y APK Android;
- build de la imagen Docker;
- smoke E2E del backend y k6 cuando se habilita el servicio local.

Cada ejecución queda visible en la pestaña **Actions** del repositorio y sus
fallos bloquean la validación del commit.
