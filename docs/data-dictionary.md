# Diccionario de datos resumido

| Entidad | Campos clave | Regla |
|---|---|---|
| `users` | `id`, `email`, `password_hash`, `google_subject`, `two_factor_enabled` | Email único; nunca se guarda una credencial bancaria |
| `user_settings` | `currency`, `language`, `timezone`, `hide_balances` | Una fila por usuario |
| `financial_accounts` | `user_id`, `institution_name`, `account_type`, `balance`, `currency` | Saldo `NUMERIC`; baja lógica con `is_active` |
| `transactions` | `account_id`, `category_id`, `kind`, `amount`, `occurred_at`, `recurring_id` | `kind` income/expense y monto positivo |
| `transfers` | `source_account_id`, `destination_account_id`, `amount` | Ajuste atómico de dos cuentas |
| `budgets` | `amount`, `starts_on`, `ends_on`, alertas 50/75/90/100 | Utilización derivada de transacciones reales |
| `savings_goals` | `target_amount`, `saved_amount`, `deadline`, `periodic_contribution` | Aportes separados de gastos |
| `debts` | `initial_amount`, `outstanding_amount`, `monthly_rate_percent`, `monthly_payment` | Tasa mensual explícita; EA derivada |
| `receipts` | `raw_text`, `merchant_name`, `total_amount`, `status`, `storage_key` | Revisión antes de confirmar |
| `ai_conversations` / `ai_messages` | `user_id`, `role`, `content`, timestamps | Solo datos agregados autorizados al proveedor |
| `sync_operations` | `user_id`, `idempotency_key`, `operation_kind`, `result_id` | Evita duplicación de operaciones offline |
| `audit_logs` | `user_id`, `action`, `details`, `created_at` | Registro de eventos de seguridad y negocio |

Todos los identificadores de dominio son UUID y todos los importes monetarios son `NUMERIC(18,2)`.
