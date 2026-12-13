# API inicial

La API se publica bajo `/api/v1` y genera OpenAPI en `/docs`.

| Área | Endpoints | Protección |
|---|---|---|
| Autenticación | `POST /auth/register`, `POST /auth/login`, `POST /auth/refresh`, `/verify-email*`, `/password-reset*` | Pública |
| Usuario | `GET /users/me`, `PUT /users/me/profile`, `POST /users/me/profile-photo` | Bearer JWT |
| Ajustes | `GET/PUT /users/me/settings`, `GET /users/me/export`, `DELETE /users/me` | Bearer JWT |
| 2FA | `POST /users/me/2fa/setup`, `/enable`, `/disable`; `otp_code` en login | Bearer JWT / pública en login |
| Cuentas | `GET/POST /accounts`, `GET /accounts/institutions`, `PUT/DELETE /accounts/{id}` | Bearer JWT |
| Movimientos | `GET/POST /transactions`, filtros por cuenta/categoría/fecha/importe/etiqueta | Bearer JWT |
| Recurrentes y divisiones | `GET/POST /recurring-transactions`, `POST /recurring-transactions/{id}/run`, `POST /transactions/{id}/splits` | Bearer JWT |
| Transferencias | `POST /transfers` | Bearer JWT |
| Categorías | `GET/POST /categories` | Bearer JWT |
| Planificación | `GET/POST /budgets`, `POST /budgets/templates/50-30-20`, `GET/POST /goals`, `/goals/{id}/contributions` | Bearer JWT |
| Deudas | `GET/POST /debts`, `POST /debts/{id}/payments`, `POST /debts/simulate` | Bearer JWT |
| Calendario | `GET/POST /subscriptions`, `GET/POST /reminders`, `GET /calendar` | Bearer JWT |
| Reportes | `GET /reports/summary`, `GET /reports/transactions.csv`, `/transactions.xlsx`, `/transactions.pdf` | Bearer JWT |
| FinTrack AI | `POST /ai/ask`, `GET /ai/insights`, `GET /ai/conversations*` | Bearer JWT; OpenAI opcional |
| Importación | `POST /imports/csv/preview`, `/imports/xlsx/preview`, `/imports/pdf/preview`, `POST /imports/{id}/commit` | Bearer JWT |
| Recibos | `POST /receipts/scan`, `POST /receipts/{id}/confirm` con JPG, PNG o PDF | Bearer JWT |
| Notificaciones | `GET/POST /notifications`, `POST /notifications/{id}/read`, `/notifications/devices` | Bearer JWT; FCM HTTP v1 opcional mediante credenciales de despliegue |
| Sincronización | `POST /sync` con operaciones idempotentes offline | Bearer JWT |
| Dashboard | `GET /dashboard/summary` | Bearer JWT |
| Dashboard histórico | `GET /dashboard/history` | Bearer JWT |

Los importes se envían como strings decimales, por ejemplo `"125000.50"`. Las transferencias no crean transacciones de ingreso/gasto.
