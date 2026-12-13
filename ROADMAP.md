# Roadmap

## Fase 1 — Fundamentos (en curso)

- [x] Arquitectura modular, documentación y configuración Docker.
- [x] Backend FastAPI versionado y persistencia SQLAlchemy.
- [x] Autenticación JWT, perfil, cuentas y dashboard por usuario.
- [x] App Flutter Material 3 responsive.
- [x] Refresh-token rotation y sesiones revocables.
- [x] TOTP 2FA con validación en login.
- [x] Verificación de correo y recuperación de contraseña con tokens.
- [x] Reportes de movimientos en CSV, XLSX y PDF.
- [x] Escaneo OCR de recibos con revisión antes de guardar.
- [x] Centro de notificaciones API preparado para proveedores push.
- [x] Persistencia segura de sesión Flutter.
- [x] Migración inicial Alembic y job de build Docker en CI.
- [x] Gráfico de evolución financiera en Flutter basado en historial real.
- [x] Base de navegación/estado/cliente HTTP con GoRouter, Riverpod y Dio.
- [x] Cache local del dashboard para conservar la última vista sincronizada.
- [x] Hosts Android, iOS, Windows y web con biometría configurada.
- [x] Recurrentes, divisiones, adjuntos y confirmación de recibos.
- [x] Conversaciones persistidas y proveedor OpenAI opcional con minimización de datos.
- [x] Cola offline idempotente y sincronización segura de operaciones.
- [ ] Proveedor de correo transaccional para producción.

## Fase 2 — MVP financiero

- [x] Cuentas y resumen inicial.
- [x] Ingresos, gastos, categorías y transferencias con saldos consistentes.
- [x] Presupuestos y metas de ahorro con cálculos de backend.
- [x] Deudas, pagos y simulador de amortización.
- [x] Suscripciones, recordatorios y calendario financiero API.
- [x] Reporte financiero JSON y exportación CSV.
- [x] Asistente financiero determinista sobre métricas autorizadas.
- [x] Importación CSV con confirmación y detección de duplicados.
- [x] Ajustes de moneda, idioma, zona horaria y privacidad de saldos.
- [x] Vistas Flutter conectadas para historial, presupuestos y perfil.
- [x] Exportación y eliminación de datos personales.
- [x] Historial Flutter, filtro por tipo y formulario de movimientos conectado.
- [x] Formularios Flutter para presupuestos/deudas/suscripciones/transferencias.

## Fases 3–6

OCR, Excel/PDF, notificaciones, sincronización y hardening.
- [x] CI inicial para backend y frontend.
- [x] Seed demo y documentación de requisitos, diagramas, manual y operación.
- [ ] FCM HTTP v1, cobertura/SAST, backups y despliegue productivo.

