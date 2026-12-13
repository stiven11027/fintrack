from datetime import datetime, timedelta, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Budget, Category, Debt, FinancialAccount, Reminder, SavingsGoal, Subscription, Transaction, User
from ..schemas import DashboardHistoryPoint, DashboardResponse
from ..security import get_current_user

router = APIRouter(prefix="/dashboard", tags=["dashboard"])

@router.get("/summary", response_model=DashboardResponse)
def summary(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> DashboardResponse:
    total = db.scalar(select(func.coalesce(func.sum(FinancialAccount.balance), 0)).where(FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)))
    count = db.scalar(select(func.count()).select_from(FinancialAccount).where(FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))) or 0
    total = Decimal(str(total or 0))
    now = datetime.now(timezone.utc)
    month_start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    movements = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.occurred_at >= month_start)).all()
    monthly_income = sum((movement.amount for movement in movements if movement.kind == "income"), Decimal("0.00"))
    monthly_expenses = sum((movement.amount for movement in movements if movement.kind == "expense"), Decimal("0.00"))
    previous_start = (month_start.replace(day=1) - timedelta(days=1)).replace(day=1)
    previous_movements = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.occurred_at >= previous_start, Transaction.occurred_at < month_start)).all()
    previous_income = sum((movement.amount for movement in previous_movements if movement.kind == "income"), Decimal("0.00"))
    previous_expenses = sum((movement.amount for movement in previous_movements if movement.kind == "expense"), Decimal("0.00"))
    category_ids = {movement.category_id for movement in movements if movement.category_id}
    categories = {row.id: row.name for row in db.scalars(select(Category).where(Category.id.in_(category_ids))).all()} if category_ids else {}
    expense_by_category: dict[str, Decimal] = {}
    for movement in movements:
        if movement.kind == "expense":
            name = categories.get(movement.category_id, "Sin categoría")
            expense_by_category[name] = expense_by_category.get(name, Decimal("0.00")) + movement.amount
    debt_total = sum((debt.outstanding_amount for debt in db.scalars(select(Debt).where(Debt.user_id == current_user.id, Debt.status == "active")).all()), Decimal("0.00"))
    savings_total = sum((goal.saved_amount for goal in db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == current_user.id)).all()), Decimal("0.00"))
    active_budgets = db.scalars(select(Budget).where(Budget.user_id == current_user.id, Budget.starts_on <= now, Budget.ends_on >= now)).all()
    budget_available = Decimal("0.00")
    for budget in active_budgets:
        used = sum((row.amount for row in db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.kind == "expense", Transaction.occurred_at >= budget.starts_on, Transaction.occurred_at <= budget.ends_on, Transaction.category_id == budget.category_id if budget.category_id else True)).all()), Decimal("0.00"))
        budget_available += budget.amount - used
    upcoming: list[dict] = []
    for subscription in db.scalars(select(Subscription).where(Subscription.user_id == current_user.id, Subscription.active.is_(True)).order_by(Subscription.next_renewal).limit(5)).all():
        upcoming.append({"title": subscription.name, "due_at": subscription.next_renewal, "kind": "subscription", "amount": subscription.amount, "source_id": subscription.id})
    for reminder in db.scalars(select(Reminder).where(Reminder.user_id == current_user.id, Reminder.completed.is_(False)).order_by(Reminder.due_at).limit(5)).all():
        upcoming.append({"title": reminder.title, "due_at": reminder.due_at, "kind": reminder.kind, "amount": None, "source_id": reminder.id})
    latest = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id).order_by(Transaction.occurred_at.desc()).limit(8)).all()
    latest_payload = [{"id": row.id, "account_id": row.account_id, "category_id": row.category_id, "kind": row.kind, "amount": row.amount, "description": row.description, "occurred_at": row.occurred_at, "tags": row.tags} for row in latest]
    return DashboardResponse(net_worth=total, available_balance=total, account_count=count, monthly_income=monthly_income, monthly_expenses=monthly_expenses, total_debt=debt_total, accumulated_savings=savings_total, savings_capacity=monthly_income - monthly_expenses, budget_available=budget_available, expense_by_category=expense_by_category, previous_month_income=previous_income, previous_month_expenses=previous_expenses, upcoming_payments=upcoming, latest_transactions=latest_payload)

@router.get("/history", response_model=list[DashboardHistoryPoint])
def history(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[DashboardHistoryPoint]:
    rows = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id).order_by(Transaction.occurred_at)).all()
    by_month: dict[str, Decimal] = {}
    for row in rows:
        month = row.occurred_at.strftime("%Y-%m") if row.occurred_at else "unknown"
        by_month[month] = by_month.get(month, Decimal("0.00")) + (row.amount if row.kind == "income" else -row.amount)
    cumulative = Decimal("0.00")
    return [DashboardHistoryPoint(month=month, net_flow=flow, cumulative_flow=(cumulative := cumulative + flow)) for month, flow in sorted(by_month.items())]
