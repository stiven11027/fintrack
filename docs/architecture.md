# Arquitectura

```mermaid
flowchart LR
  Flutter -->|HTTPS REST /api/v1| FastAPI
  FastAPI --> Domain[Servicios y reglas de dominio]
  Domain --> SQLAlchemy
  SQLAlchemy --> PostgreSQL
  SQLAlchemy --> SQLite[SQLite local/test]
```

Los routers reciben/validan solicitudes, la seguridad resuelve el usuario autenticado, y cada consulta financiera incluye el `user_id` del usuario actual. Los siguientes módulos moverán reglas de negocio a servicios y repositorios explícitos.

