import os
from io import BytesIO
from datetime import datetime, timezone
os.environ["DATABASE_URL"] = "sqlite:///./test_fintrack.db"
os.environ["SECRET_KEY"] = "test-secret-key-with-at-least-32-bytes"
from fastapi.testclient import TestClient
from reportlab.pdfgen import canvas
from openpyxl import Workbook
from app.db import Base, engine
from app.main import app
from app.security import totp_code

Base.metadata.drop_all(bind=engine)
Base.metadata.create_all(bind=engine)
client = TestClient(app)

def test_health():
    assert client.get("/health").json()["status"] == "ok"

def test_register_account_and_dashboard_are_user_scoped():
    response = client.post("/api/v1/auth/register", json={"email": "a@example.com", "full_name": "Ana Test", "password": "Password123!"})
    assert response.status_code == 201
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    created = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Bolsillo", "account_type": "wallet", "balance": "125000.50"})
    assert created.status_code == 201
    summary = client.get("/api/v1/dashboard/summary", headers=headers)
    assert summary.json()["available_balance"] == "125000.50"

    second = client.post("/api/v1/auth/register", json={"email": "b@example.com", "full_name": "Beto Test", "password": "Password123!"})
    second_headers = {"Authorization": f"Bearer {second.json()['access_token']}"}
    assert client.get("/api/v1/accounts", headers=second_headers).json() == []

def test_transactions_and_transfers_preserve_account_semantics():
    response = client.post("/api/v1/auth/register", json={"email": "finance@example.com", "full_name": "Finance Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    source = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Bancolombia", "name": "Origen", "account_type": "savings", "balance": "1000.00"}).json()
    destination = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Destino", "account_type": "wallet", "balance": "0.00"}).json()
    category = client.post("/api/v1/categories", headers=headers, json={"name": "Salario", "kind": "income"}).json()
    movement = client.post("/api/v1/transactions", headers=headers, json={"account_id": source["id"], "category_id": category["id"], "kind": "income", "amount": "500.00", "description": "Pago", "occurred_at": datetime.now(timezone.utc).isoformat()})
    assert movement.status_code == 201
    transfer = client.post("/api/v1/transfers", headers=headers, json={"source_account_id": source["id"], "destination_account_id": destination["id"], "amount": "300.00", "description": "Ahorro"})
    assert transfer.status_code == 201
    accounts = {account["name"]: account["balance"] for account in client.get("/api/v1/accounts", headers=headers).json()}
    assert accounts == {"Origen": "1200.00", "Destino": "300.00"}
    dashboard = client.get("/api/v1/dashboard/summary", headers=headers).json()
    assert dashboard["monthly_income"] == "500.00"
    assert dashboard["monthly_expenses"] == "0.00"

def test_budget_usage_and_savings_goal_progress_are_calculated():
    response = client.post("/api/v1/auth/register", json={"email": "plan@example.com", "full_name": "Plan Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Diaria", "account_type": "wallet", "balance": "1000.00"}).json()
    category = client.post("/api/v1/categories", headers=headers, json={"name": "Comida", "kind": "expense"}).json()
    now = datetime.now(timezone.utc)
    movement = client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "category_id": category["id"], "kind": "expense", "amount": "125.00", "description": "Almuerzo", "occurred_at": now.isoformat()})
    assert movement.status_code == 201
    budget = client.post("/api/v1/budgets", headers=headers, json={"name": "Comida del mes", "amount": "500.00", "starts_on": "2026-12-01T00:00:00Z", "ends_on": "2026-12-31T23:59:59Z", "category_id": category["id"]})
    assert budget.status_code == 201
    assert budget.json()["used_amount"] == "125.00"
    goal = client.post("/api/v1/goals", headers=headers, json={"name": "Fondo de emergencia", "target_amount": "1000.00", "periodic_contribution": "100.00", "priority": "high"}).json()
    contribution = client.post(f"/api/v1/goals/{goal['id']}/contributions", headers=headers, json={"amount": "250.00"})
    assert contribution.status_code == 200
    assert contribution.json()["progress_percent"] == "25.00"

def test_debt_payment_and_amortization_keep_interest_explicit():
    response = client.post("/api/v1/auth/register", json={"email": "debt@example.com", "full_name": "Debt Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    debt = client.post("/api/v1/debts", headers=headers, json={"creditor": "Banco", "debt_type": "personal", "initial_amount": "1000.00", "monthly_rate_percent": "1.00", "installments": 12, "start_date": "2026-12-01T00:00:00Z", "monthly_payment": "100.00"})
    assert debt.status_code == 201
    assert debt.json()["annual_effective_rate_percent"] == "12.68"
    payment = client.post(f"/api/v1/debts/{debt.json()['id']}/payments", headers=headers, json={"amount": "100.00"})
    assert payment.status_code == 201
    assert payment.json()["interest_amount"] == "10.00"
    assert payment.json()["principal_amount"] == "90.00"
    simulation = client.post("/api/v1/debts/simulate", headers=headers, json={"principal": "1000.00", "monthly_rate_percent": "1.00", "monthly_payment": "100.00"})
    assert simulation.status_code == 200
    assert simulation.json()["estimated_installments"] == 11

def test_subscriptions_and_calendar_are_user_scoped_and_sorted():
    response = client.post("/api/v1/auth/register", json={"email": "calendar@example.com", "full_name": "Calendar Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    subscription = client.post("/api/v1/subscriptions", headers=headers, json={"name": "Spotify", "amount": "19900.00", "frequency": "monthly", "next_renewal": "2026-12-20T08:00:00Z"})
    assert subscription.status_code == 201
    reminder = client.post("/api/v1/reminders", headers=headers, json={"title": "Pagar servicios", "kind": "bill", "due_at": "2026-12-10T08:00:00Z"})
    assert reminder.status_code == 201
    events = client.get("/api/v1/calendar", headers=headers, params={"start": "2026-12-01T00:00:00Z", "end": "2026-12-31T23:59:59Z"})
    assert [event["kind"] for event in events.json()] == ["bill", "subscription"]
    other = client.post("/api/v1/auth/register", json={"email": "other-calendar@example.com", "full_name": "Other Test", "password": "Password123!"})
    other_events = client.get("/api/v1/calendar", headers={"Authorization": f"Bearer {other.json()['access_token']}"})
    assert other_events.json() == []

def test_reports_use_real_transactions_and_export_csv():
    response = client.post("/api/v1/auth/register", json={"email": "reports@example.com", "full_name": "Reports Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nu", "name": "Principal", "account_type": "savings", "balance": "0.00"}).json()
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "income", "amount": "1000.00", "description": "Pago", "occurred_at": "2026-12-10T08:00:00Z"})
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "expense", "amount": "250.00", "description": "Compra", "occurred_at": "2026-12-11T08:00:00Z"})
    report = client.get("/api/v1/reports/summary", headers=headers, params={"start": "2026-12-01T00:00:00Z", "end": "2026-12-31T23:59:59Z"})
    assert report.json()["income"] == "1000.00"
    assert report.json()["expenses"] == "250.00"
    csv_report = client.get("/api/v1/reports/transactions.csv", headers=headers, params={"start": "2026-12-01T00:00:00Z", "end": "2026-12-31T23:59:59Z"})
    assert csv_report.status_code == 200
    assert "Pago" in csv_report.text and "Compra" in csv_report.text

def test_refresh_tokens_rotate_and_cannot_be_reused():
    response = client.post("/api/v1/auth/register", json={"email": "refresh@example.com", "full_name": "Refresh Test", "password": "Password123!"})
    first_refresh = response.json()["refresh_token"]
    rotated = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert rotated.status_code == 200
    assert rotated.json()["refresh_token"] != first_refresh
    reused = client.post("/api/v1/auth/refresh", json={"refresh_token": first_refresh})
    assert reused.status_code == 401

def test_ai_answers_from_verified_user_metrics_without_mutations():
    response = client.post("/api/v1/auth/register", json={"email": "ai@example.com", "full_name": "AI Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Diaria", "account_type": "wallet", "balance": "0.00"}).json()
    category = client.post("/api/v1/categories", headers=headers, json={"name": "Transporte", "kind": "expense"}).json()
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "category_id": category["id"], "kind": "expense", "amount": "75000.00", "description": "Taxi"})
    answer = client.post("/api/v1/ai/ask", headers=headers, json={"question": "¿En qué categoría gasto más?"})
    assert answer.status_code == 200
    assert "Transporte" in answer.json()["answer"]
    assert "no constituye asesoramiento" in answer.json()["disclaimer"]
    insights = client.get("/api/v1/ai/insights", headers=headers)
    assert insights.status_code == 200 and "unusual_expenses" in insights.json()

def test_csv_import_requires_preview_and_commit_and_deduplicates():
    response = client.post("/api/v1/auth/register", json={"email": "import@example.com", "full_name": "Import Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nu", "name": "Importada", "account_type": "savings", "balance": "100.00"}).json()
    csv_data = f"account_id,kind,amount,description,occurred_at\n{account['id']},expense,25.00,Café,2026-12-12T10:00:00+00:00\n{account['id']},expense,nope,Inválida,2026-12-12T11:00:00+00:00"
    preview = client.post("/api/v1/imports/csv/preview", headers=headers, json={"csv_data": csv_data})
    assert preview.status_code == 201
    assert preview.json()["valid_rows"] == 1 and len(preview.json()["errors"]) == 1
    committed = client.post(f"/api/v1/imports/{preview.json()['batch_id']}/commit", headers=headers)
    assert committed.json()["imported_rows"] == 1
    reused = client.post(f"/api/v1/imports/{preview.json()['batch_id']}/commit", headers=headers)
    assert reused.status_code == 409

def test_user_settings_are_persisted_and_isolated():
    response = client.post("/api/v1/auth/register", json={"email": "settings@example.com", "full_name": "Settings Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    initial = client.get("/api/v1/users/me/settings", headers=headers)
    assert initial.json()["currency"] == "COP"
    updated = client.put("/api/v1/users/me/settings", headers=headers, json={"currency": "USD", "language": "en", "timezone": "America/New_York", "hide_balances": True})
    assert updated.status_code == 200
    assert updated.json()["hide_balances"] is True
    other = client.post("/api/v1/auth/register", json={"email": "other-settings@example.com", "full_name": "Other Settings", "password": "Password123!"})
    other_settings = client.get("/api/v1/users/me/settings", headers={"Authorization": f"Bearer {other.json()['access_token']}"})
    assert other_settings.json()["currency"] == "COP"

def test_personal_data_export_and_account_deletion_are_scoped():
    response = client.post("/api/v1/auth/register", json={"email": "privacy@example.com", "full_name": "Privacy Test", "password": "Password123!"})
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Privada", "account_type": "wallet", "balance": "10.00"})
    exported = client.get("/api/v1/users/me/export", headers=headers)
    assert exported.status_code == 200
    assert exported.json()["user"]["email"] == "privacy@example.com"
    deleted = client.delete("/api/v1/users/me", headers=headers)
    assert deleted.status_code == 204
    assert client.get("/api/v1/users/me", headers=headers).status_code == 401

def test_totp_two_factor_is_required_and_can_be_disabled_with_valid_code():
    response = client.post("/api/v1/auth/register", json={"email": "2fa@example.com", "full_name": "Two Factor", "password": "Password123!"})
    token = response.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    setup = client.post("/api/v1/users/me/2fa/setup", headers=headers)
    secret = setup.json()["secret"]
    enabled = client.post("/api/v1/users/me/2fa/enable", headers=headers, json={"code": totp_code(secret)})
    assert enabled.status_code == 200 and enabled.json()["two_factor_enabled"] is True
    denied = client.post("/api/v1/auth/login", json={"email": "2fa@example.com", "password": "Password123!"})
    assert denied.status_code == 401
    login = client.post("/api/v1/auth/login", json={"email": "2fa@example.com", "password": "Password123!", "otp_code": totp_code(secret)})
    assert login.status_code == 200
    disabled = client.post("/api/v1/users/me/2fa/disable", headers=headers, json={"code": totp_code(secret)})
    assert disabled.status_code == 200 and disabled.json()["two_factor_enabled"] is False

def test_email_verification_and_password_reset_tokens_are_single_use():
    response = client.post("/api/v1/auth/register", json={"email": "recovery@example.com", "full_name": "Recovery Test", "password": "Password123!"})
    verify_request = client.post("/api/v1/auth/verify-email/request", json={"email": "recovery@example.com"})
    verify_token = verify_request.json()["development_token"]
    verified = client.post("/api/v1/auth/verify-email", json={"token": verify_token})
    assert verified.status_code == 200 and verified.json()["email_verified"] is True
    assert client.post("/api/v1/auth/verify-email", json={"token": verify_token}).status_code == 400
    reset_request = client.post("/api/v1/auth/password-reset/request", json={"email": "recovery@example.com"})
    reset = client.post("/api/v1/auth/password-reset", json={"token": reset_request.json()["development_token"], "new_password": "NewPassword123!"})
    assert reset.status_code == 200
    assert client.post("/api/v1/auth/login", json={"email": "recovery@example.com", "password": "NewPassword123!"}).status_code == 200

def test_excel_and_pdf_reports_are_generated_from_transactions():
    response = client.post("/api/v1/auth/register", json={"email": "exports@example.com", "full_name": "Exports Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nu", "name": "Export", "account_type": "wallet", "balance": "0.00"}).json()
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "income", "amount": "100.00", "description": "Exportable"})
    xlsx = client.get("/api/v1/reports/transactions.xlsx", headers=headers)
    pdf = client.get("/api/v1/reports/transactions.pdf", headers=headers)
    assert xlsx.status_code == 200 and xlsx.content[:2] == b"PK"
    assert pdf.status_code == 200 and pdf.content[:4] == b"%PDF"

def test_receipt_scan_extracts_text_from_pdf_and_requires_review():
    response = client.post("/api/v1/auth/register", json={"email": "receipt@example.com", "full_name": "Receipt Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    pdf = BytesIO()
    document = canvas.Canvas(pdf)
    document.drawString(40, 780, "Supermercado FinTrack")
    document.drawString(40, 760, "Fecha 12/12/2026")
    document.drawString(40, 740, "Total $ 12.500")
    document.save()
    scan = client.post("/api/v1/receipts/scan", headers=headers, files={"file": ("receipt.pdf", pdf.getvalue(), "application/pdf")})
    assert scan.status_code == 201
    assert scan.json()["status"] == "review"
    assert "Supermercado" in scan.json()["raw_text"]
    assert scan.json()["total_amount"] == "12500.00"
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Recibos", "account_type": "wallet", "balance": "20000.00"}).json()
    confirmed = client.post(f"/api/v1/receipts/{scan.json()['id']}/confirm", headers=headers, json={"account_id": account["id"], "description": "Compra supermercado"})
    assert confirmed.status_code == 201 and confirmed.json()["amount"] == "12500.00"
    assert client.post(f"/api/v1/receipts/{scan.json()['id']}/confirm", headers=headers, json={"account_id": account["id"], "description": "Duplicado"}).status_code == 409

def test_notifications_are_user_scoped_and_mark_read():
    response = client.post("/api/v1/auth/register", json={"email": "notifications@example.com", "full_name": "Notifications Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    notification = client.post("/api/v1/notifications", headers=headers, json={"title": "Presupuesto", "body": "Llegaste al 75%", "kind": "budget"})
    assert notification.status_code == 201 and notification.json()["read_at"] is None
    marked = client.post(f"/api/v1/notifications/{notification.json()['id']}/read", headers=headers)
    assert marked.status_code == 200 and marked.json()["read_at"] is not None
    other = client.post("/api/v1/auth/register", json={"email": "other-notifications@example.com", "full_name": "Other Notifications", "password": "Password123!"})
    assert client.get("/api/v1/notifications", headers={"Authorization": f"Bearer {other.json()['access_token']}"}).json() == []

def test_device_tokens_are_registered_and_revoked_per_user():
    response = client.post("/api/v1/auth/register", json={"email": "devices@example.com", "full_name": "Devices Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    device = client.post("/api/v1/notifications/devices", headers=headers, json={"token": "fcm-device-token-123456", "platform": "windows"})
    assert device.status_code == 201 and device.json()["active"] is True
    repeated = client.post("/api/v1/notifications/devices", headers=headers, json={"token": "fcm-device-token-123456", "platform": "windows"})
    assert repeated.status_code == 201 and repeated.json()["id"] == device.json()["id"]
    removed = client.delete(f"/api/v1/notifications/devices/{device.json()['id']}", headers=headers)
    assert removed.status_code == 204

def test_dashboard_history_is_calculated_from_real_cash_flow():
    response = client.post("/api/v1/auth/register", json={"email": "history@example.com", "full_name": "History Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "History", "account_type": "wallet", "balance": "0.00"}).json()
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "income", "amount": "100.00", "description": "Ingreso", "occurred_at": "2026-11-01T08:00:00Z"})
    client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "expense", "amount": "25.00", "description": "Gasto", "occurred_at": "2026-11-01T09:00:00Z"})
    history = client.get("/api/v1/dashboard/history", headers=headers)
    assert history.status_code == 200
    assert history.json() == [{"month": "2026-11", "net_flow": "75.00", "cumulative_flow": "75.00"}]

def test_extended_financial_workflows_are_persisted_and_filtered():
    response = client.post("/api/v1/auth/register", json={"email": "extended@example.com", "full_name": "Extended Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    institutions = client.get("/api/v1/accounts/institutions", headers=headers)
    assert institutions.status_code == 200 and "Bancolombia" in {row["name"] for row in institutions.json()}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Extendida", "account_type": "wallet", "balance": "1000.00"}).json()
    category = client.post("/api/v1/categories", headers=headers, json={"name": "Compras", "kind": "expense"}).json()
    movement = client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "category_id": category["id"], "kind": "expense", "amount": "100.00", "description": "Compra dividida", "tags": "hogar"}).json()
    attachment = client.post(f"/api/v1/transactions/{movement['id']}/attachments", headers=headers, files={"file": ("factura.png", b"fake-image", "image/png")})
    assert attachment.status_code == 201 and client.get(f"/api/v1/transactions/{movement['id']}/attachments", headers=headers).json()[0]["filename"] == "factura.png"
    filtered = client.get("/api/v1/transactions", headers=headers, params={"tag": "hogar", "max_amount": "100.00"})
    assert filtered.status_code == 200 and len(filtered.json()) == 1
    split = client.post(f"/api/v1/transactions/{movement['id']}/splits", headers=headers, json=[{"category_id": category["id"], "description": "Parte 1", "amount": "60.00"}, {"description": "Parte 2", "amount": "40.00"}])
    assert split.status_code == 201 and len(split.json()) == 2
    recurring = client.post("/api/v1/recurring-transactions", headers=headers, json={"account_id": account["id"], "kind": "expense", "amount": "20.00", "description": "Mercado", "frequency": "monthly", "next_occurrence": "2027-01-01T08:00:00Z"})
    assert recurring.status_code == 201 and len(client.get("/api/v1/recurring-transactions", headers=headers).json()) == 1
    generated = client.post(f"/api/v1/recurring-transactions/{recurring.json()['id']}/run", headers=headers)
    assert generated.status_code == 201 and generated.json()["recurring_id"] == recurring.json()["id"]
    profile = client.put("/api/v1/users/me/profile", headers=headers, json={"full_name": "Nombre Actualizado", "profile_photo_url": "https://example.com/avatar.png"})
    assert profile.status_code == 200 and profile.json()["profile_photo_url"].endswith("avatar.png")
    photo = client.post("/api/v1/users/me/profile-photo", headers=headers, files={"file": ("avatar.png", b"fake-image", "image/png")})
    assert photo.status_code == 200 and photo.json()["profile_photo_url"].startswith("profiles/")

def test_uncategorized_transaction_gets_a_default_category():
    response = client.post("/api/v1/auth/register", json={"email": "classification@example.com", "full_name": "Classification Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Clasificación", "account_type": "wallet", "balance": "100.00"}).json()
    movement = client.post("/api/v1/transactions", headers=headers, json={"account_id": account["id"], "kind": "expense", "amount": "10.00", "description": "Almuerzo en restaurante"})
    assert movement.status_code == 201 and movement.json()["category_id"] is not None

def test_sync_endpoint_is_idempotent_for_offline_operations():
    response = client.post("/api/v1/auth/register", json={"email": "sync@example.com", "full_name": "Sync Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nequi", "name": "Offline", "account_type": "wallet", "balance": "0.00"}).json()
    operation = {"idempotency_key": "offline-operation-001", "operation_kind": "transaction", "payload": {"account_id": account["id"], "kind": "income", "amount": "80.00", "description": "Ingreso offline", "occurred_at": "2026-12-12T10:00:00+00:00"}}
    applied = client.post("/api/v1/sync", headers=headers, json={"operations": [operation]})
    repeated = client.post("/api/v1/sync", headers=headers, json={"operations": [operation]})
    assert applied.status_code == 200 and applied.json()["results"][0]["status"] == "applied"
    assert repeated.status_code == 200 and repeated.json()["results"][0]["status"] == "already_applied"

def test_xlsx_import_has_preview_and_reuses_the_commit_flow():
    response = client.post("/api/v1/auth/register", json={"email": "xlsx@example.com", "full_name": "Xlsx Test", "password": "Password123!"})
    headers = {"Authorization": f"Bearer {response.json()['access_token']}"}
    account = client.post("/api/v1/accounts", headers=headers, json={"institution_name": "Nu", "name": "Excel", "account_type": "savings", "balance": "0.00"}).json()
    workbook = Workbook()
    sheet = workbook.active
    sheet.append(["account_id", "kind", "amount", "description", "occurred_at"])
    sheet.append([account["id"], "income", "55.00", "Excel", "2026-12-12T10:00:00+00:00"])
    output = BytesIO()
    workbook.save(output)
    preview = client.post("/api/v1/imports/xlsx/preview", headers=headers, files={"file": ("movimientos.xlsx", output.getvalue(), "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")})
    assert preview.status_code == 201 and preview.json()["valid_rows"] == 1
