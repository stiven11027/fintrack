# Instalación y despliegue

## Desarrollo local

```powershell
Copy-Item .env.example .env
docker compose up --build
docker compose exec api python -m alembic upgrade head
python scripts/seed_demo.py
cd frontend
flutter pub get
flutter run -d windows
```

Sin Docker, instala `backend/requirements.txt`, configura `DATABASE_URL` y ejecuta `uvicorn app.main:app --reload --app-dir backend`.

## Producción

- Usa PostgreSQL gestionado, Redis gestionado, HTTPS, secretos del proveedor y backups cifrados.
- Configura `OPENAI_API_KEY`, `GOOGLE_CLIENT_ID` y el proveedor FCM solo en el entorno de despliegue.
- Ejecuta migraciones antes de arrancar réplicas, verifica `/health`, y conserva logs sin datos financieros sensibles.
- Configura correo transaccional y FCM HTTP v1 con credenciales de servicio; ambos quedan deshabilitados por defecto.
