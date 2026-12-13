# Diagramas técnicos

## Entidad-relación

```mermaid
erDiagram
  USERS ||--|| USER_SETTINGS : has
  USERS ||--o{ FINANCIAL_ACCOUNTS : owns
  USERS ||--o{ TRANSACTIONS : records
  USERS ||--o{ BUDGETS : plans
  USERS ||--o{ SAVINGS_GOALS : targets
  USERS ||--o{ DEBTS : owes
  USERS ||--o{ SUBSCRIPTIONS : renews
  USERS ||--o{ AI_CONVERSATIONS : starts
  AI_CONVERSATIONS ||--o{ AI_MESSAGES : contains
  TRANSACTIONS ||--o{ TRANSACTION_SPLITS : divides
  TRANSACTIONS ||--o{ TRANSACTION_ATTACHMENTS : has
  SAVINGS_GOALS ||--o{ SAVINGS_CONTRIBUTIONS : receives
  DEBTS ||--o{ DEBT_PAYMENTS : receives
```

## Casos de uso

```mermaid
flowchart LR
  User((Usuario)) --> Auth[Autenticarse]
  User --> Finance[Registrar movimientos]
  User --> Plan[Planificar presupuesto y metas]
  User --> Debt[Simular y pagar deudas]
  User --> Reports[Generar reportes]
  User --> AI[Consultar FinTrack AI]
  AI --> Metrics[Funciones verificables del backend]
```

## Secuencia de confirmación OCR

```mermaid
sequenceDiagram
  participant U as Flutter
  participant A as FastAPI
  participant O as OCR
  participant D as PostgreSQL
  U->>A: POST /receipts/scan
  A->>O: Extraer texto y campos
  O-->>A: Merchant, fecha, total, categoría sugerida
  A->>D: Guardar receipt(status=review)
  A-->>U: Datos para revisión
  U->>A: POST /receipts/{id}/confirm
  A->>D: Crear transacción y actualizar saldo atómicamente
  A-->>U: Transacción confirmada
```
