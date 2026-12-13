# Base de datos

El esquema normalizado usa UUID para entidades de usuario y `NUMERIC(18,2)` para dinero. La migración `0001_initial` crea el núcleo y `0002_extended_finance_features` añade recurrentes, divisiones, adjuntos, aportes persistidos y conversaciones IA.

Entidades principales: `users`, `user_settings`, `user_sessions`, `user_action_tokens`, `financial_institutions`, `financial_accounts`, `categories`, `transactions`, `transaction_splits`, `transaction_attachments`, `recurring_transactions`, `transfers`, `budgets`, `budget_categories`, `savings_goals`, `savings_contributions`, `debts`, `debt_payments`, `subscriptions`, `reminders`, `receipts`, `import_batches`, `notifications`, `device_tokens`, `ai_conversations`, `ai_messages` y `audit_logs`.

Reglas de integridad:

- Todo movimiento y consulta financiera se filtra por `user_id`.
- Una transferencia solo modifica saldos de origen y destino; no crea ingreso/gasto.
- Un aporte de meta se guarda en `savings_contributions` y no se registra como gasto.
- Los pagos de deuda separan principal e interés.
- Los recibos se mantienen en estado `review` hasta confirmación explícita.
- Los refresh tokens se almacenan únicamente como hashes en `user_sessions`.

En desarrollo, `Base.metadata.create_all` permite arrancar rápidamente una base vacía; los entornos persistentes deben ejecutar `alembic upgrade head`.

