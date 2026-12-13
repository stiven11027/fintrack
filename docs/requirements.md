# Requisitos y criterios de aceptación

## Funcionales

1. Un usuario puede registrarse, iniciar sesión, renovar y revocar sesiones, activar 2FA, verificar correo, restablecer contraseña, exportar y eliminar sus datos.
2. Puede administrar cuentas manuales colombianas, registrar ingresos/gastos, categorizar, filtrar, dividir movimientos y transferir entre cuentas sin doble contabilización.
3. Puede crear recurrentes, presupuestos, metas, deudas, pagos, suscripciones y recordatorios; los cálculos se ejecutan en backend con `Decimal`.
4. Puede escanear un recibo, revisar lo extraído y confirmarlo como transacción; también puede previsualizar, deduplicar y confirmar CSV.
5. Puede consultar dashboard, historial, reportes CSV/XLSX/PDF, notificaciones y conversaciones educativas con FinTrack AI.

## No funcionales

- Control de acceso por usuario, Argon2id, JWT corto y refresh rotation.
- PostgreSQL en Compose, SQLite para desarrollo/pruebas, Alembic para cambios y Redis opcional para cache/rate limiting.
- Flutter Material 3 para Android, iOS, Windows y web; almacenamiento seguro de sesión y biometría cuando el dispositivo lo permite.
- API OpenAPI, pruebas automatizadas, CI, logs de auditoría y configuración sin secretos versionados.

## Historias de usuario representativas

- Como usuario colombiano, quiero ver mis saldos en COP y ocultarlos para proteger mi privacidad.
- Como usuario, quiero registrar una transferencia y que no aparezca como ingreso ni gasto.
- Como usuario, quiero saber cuánto necesito aportar por periodo para alcanzar una meta.
- Como usuario, quiero revisar los datos OCR antes de descontar dinero de una cuenta.
- Como usuario, quiero preguntar a FinTrack AI y recibir cifras verificables con un aviso educativo.
