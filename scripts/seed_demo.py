"""Create an idempotent Colombian demo dataset for local development."""
import os
import sys
from datetime import datetime, timedelta, timezone
from decimal import Decimal

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "backend"))

from sqlalchemy import select

from app.db import Base, SessionLocal, engine
from app.models import (
    Budget, Category, Debt, FinancialAccount, Reminder, RecurringTransaction,
    SavingsGoal, Subscription, Transaction, User, UserSettings,
)
from app.security import hash_password

EMAIL = os.getenv("DEMO_EMAIL", "demo@fintrack.app")
PASSWORD = os.getenv("DEMO_PASSWORD", "Demo1234!")

def month_start(value: datetime, offset: int = 0) -> datetime:
    month = value.month - 1 + offset
    year, month = value.year + month // 12, month % 12 + 1
    return value.replace(year=year, month=month, day=1, hour=8, minute=0, second=0, microsecond=0)

def main() -> None:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        user = db.scalar(select(User).where(User.email == EMAIL.lower()))
        if user is not None:
            print(f"Demo ya existe: {EMAIL}")
            return
        user = User(email=EMAIL.lower(), full_name="Usuario Demo", password_hash=hash_password(PASSWORD), email_verified=True)
        db.add(user)
        db.flush()
        db.add(UserSettings(user_id=user.id))
        categories = {name: Category(user_id=user.id, name=name, kind=kind) for name, kind in (
            ("Alimentación", "expense"), ("Transporte", "expense"), ("Vivienda", "expense"),
            ("Servicios públicos", "expense"), ("Entretenimiento", "expense"), ("Salario", "income"),
        )}
        db.add_all(categories.values())
        accounts = {
            "salary": FinancialAccount(user_id=user.id, institution_name="Bancolombia", name="Ahorros principal", account_type="savings", balance=Decimal("4250000")),
            "daily": FinancialAccount(user_id=user.id, institution_name="Nequi", name="Billetera diaria", account_type="wallet", balance=Decimal("580000")),
            "credit": FinancialAccount(user_id=user.id, institution_name="Nu", name="Tarjeta Nu", account_type="credit_card", balance=Decimal("-320000")),
        }
        db.add_all(accounts.values())
        db.flush()
        now = datetime.now(timezone.utc)
        for offset in range(-5, 1):
            date = month_start(now, offset)
            db.add_all([
                Transaction(user_id=user.id, account_id=accounts["salary"].id, category_id=categories["Salario"].id, kind="income", amount=Decimal("3500000"), description="Salario mensual demo", occurred_at=date),
                Transaction(user_id=user.id, account_id=accounts["daily"].id, category_id=categories["Alimentación"].id, kind="expense", amount=Decimal("320000"), description="Mercado y alimentación", occurred_at=date + timedelta(days=2)),
                Transaction(user_id=user.id, account_id=accounts["daily"].id, category_id=categories["Transporte"].id, kind="expense", amount=Decimal("145000"), description="Transporte del mes", occurred_at=date + timedelta(days=4)),
                Transaction(user_id=user.id, account_id=accounts["salary"].id, category_id=categories["Vivienda"].id, kind="expense", amount=Decimal("900000"), description="Arriendo", occurred_at=date + timedelta(days=5)),
                Transaction(user_id=user.id, account_id=accounts["salary"].id, category_id=categories["Servicios públicos"].id, kind="expense", amount=Decimal("180000"), description="Servicios públicos", occurred_at=date + timedelta(days=8)),
            ])
        db.add(RecurringTransaction(user_id=user.id, account_id=accounts["salary"].id, category_id=categories["Salario"].id, kind="income", amount=Decimal("3500000"), description="Salario recurrente", frequency="monthly", next_occurrence=month_start(now, 1)))
        db.add_all([
            Debt(user_id=user.id, creditor="Banco Demo", debt_type="personal", initial_amount=Decimal("12000000"), outstanding_amount=Decimal("7800000"), monthly_rate_percent=Decimal("1.20"), installments=24, start_date=month_start(now, -8), due_date=month_start(now, 1), monthly_payment=Decimal("620000"), status="active"),
            Debt(user_id=user.id, creditor="Tarjeta Nu", debt_type="credit_card", initial_amount=Decimal("3000000"), outstanding_amount=Decimal("1250000"), monthly_rate_percent=Decimal("2.00"), installments=12, start_date=month_start(now, -4), due_date=month_start(now, 1), monthly_payment=Decimal("180000"), status="active"),
        ])
        db.add_all([
            SavingsGoal(user_id=user.id, name="Computador", target_amount=Decimal("6000000"), saved_amount=Decimal("1800000"), deadline=month_start(now, 8), periodic_contribution=Decimal("525000"), priority="high"),
            SavingsGoal(user_id=user.id, name="Viaje", target_amount=Decimal("4500000"), saved_amount=Decimal("1250000"), deadline=month_start(now, 10), periodic_contribution=Decimal("325000"), priority="medium"),
            SavingsGoal(user_id=user.id, name="Fondo de emergencia", target_amount=Decimal("10000000"), saved_amount=Decimal("3200000"), deadline=month_start(now, 18), periodic_contribution=Decimal("380000"), priority="high"),
        ])
        current = month_start(now)
        period_end = month_start(now, 1) - timedelta(seconds=1)
        db.add_all([
            Budget(user_id=user.id, name="Alimentación mensual", amount=Decimal("500000"), starts_on=current, ends_on=period_end, category_id=categories["Alimentación"].id),
            Budget(user_id=user.id, name="Transporte mensual", amount=Decimal("250000"), starts_on=current, ends_on=period_end, category_id=categories["Transporte"].id),
            Budget(user_id=user.id, name="Regla 50/30/20 — necesidades", amount=Decimal("1750000"), starts_on=current, ends_on=period_end),
        ])
        db.add_all([
            Subscription(user_id=user.id, name="Netflix", amount=Decimal("26900"), currency="COP", frequency="monthly", next_renewal=now + timedelta(days=8)),
            Subscription(user_id=user.id, name="Spotify", amount=Decimal("17900"), currency="COP", frequency="monthly", next_renewal=now + timedelta(days=15)),
            Subscription(user_id=user.id, name="Google One", amount=Decimal("89900"), currency="COP", frequency="yearly", next_renewal=now + timedelta(days=40)),
        ])
        db.add_all([
            Reminder(user_id=user.id, title="Pago cuota crédito", due_at=now + timedelta(days=5), kind="debt"),
            Reminder(user_id=user.id, title="Revisar presupuesto mensual", due_at=now + timedelta(days=10), kind="budget"),
        ])
        db.commit()
        print(f"Demo creada: {EMAIL} (datos ficticios, seis meses)")
    finally:
        db.close()

if __name__ == "__main__":
    main()
