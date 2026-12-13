from datetime import datetime, timezone
from decimal import Decimal
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import Budget, Category, FinancialAccount, Notification, SavingsContribution, SavingsGoal, Transaction, User
from ..schemas import (BudgetCreate, BudgetResponse, SavingsContributionCreate,
                       SavingsGoalCreate, SavingsGoalResponse, BudgetTemplateRequest,
                       SavingsContributionResponse)
from ..security import get_current_user

router = APIRouter(tags=["planning"])

def _budget_view(budget: Budget, db: Session) -> BudgetResponse:
    query = select(Transaction).where(Transaction.user_id == budget.user_id, Transaction.kind == "expense", Transaction.occurred_at >= budget.starts_on, Transaction.occurred_at <= budget.ends_on)
    if budget.category_id:
        query = query.where(Transaction.category_id == budget.category_id)
    if budget.account_id:
        query = query.where(Transaction.account_id == budget.account_id)
    used = sum((row.amount for row in db.scalars(query).all()), Decimal("0.00"))
    remaining = budget.amount - used
    percent = (used / budget.amount * Decimal("100")).quantize(Decimal("0.01")) if budget.amount else Decimal("0.00")
    thresholds = ((Decimal("100"), budget.alert_100), (Decimal("90"), budget.alert_90), (Decimal("75"), budget.alert_75), (Decimal("50"), budget.alert_50))
    threshold = next((value for value, enabled in thresholds if enabled and percent >= value), None)
    if threshold is not None:
        kind = f"budget_threshold:{budget.id}:{threshold}"
        exists = db.scalar(select(Notification).where(Notification.user_id == budget.user_id, Notification.kind == kind))
        if exists is None:
            db.add(Notification(user_id=budget.user_id, title=f"Presupuesto al {threshold}%", body=f"{budget.name} alcanzó el {threshold}% de consumo.", kind=kind))
            db.commit()
    return BudgetResponse.model_validate(budget).model_copy(update={"used_amount": used, "remaining_amount": remaining, "usage_percent": percent})

@router.post("/budgets", response_model=BudgetResponse, status_code=201)
def create_budget(payload: BudgetCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> BudgetResponse:
    if payload.ends_on <= payload.starts_on:
        raise HTTPException(status_code=400, detail="El periodo del presupuesto no es válido")
    if payload.category_id and db.scalar(select(Category).where(Category.id == payload.category_id, Category.user_id == current_user.id)) is None:
        raise HTTPException(status_code=404, detail="Categoría no encontrada")
    if payload.account_id and db.scalar(select(FinancialAccount).where(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id)) is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    budget = Budget(user_id=current_user.id, **payload.model_dump())
    db.add(budget); db.commit(); db.refresh(budget)
    return _budget_view(budget, db)

@router.get("/budgets", response_model=list[BudgetResponse])
def list_budgets(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[BudgetResponse]:
    budgets = db.scalars(select(Budget).where(Budget.user_id == current_user.id).order_by(Budget.starts_on.desc())).all()
    return [_budget_view(budget, db) for budget in budgets]

@router.post("/budgets/templates/50-30-20", response_model=list[BudgetResponse], status_code=201)
def create_50_30_20(payload: BudgetTemplateRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[BudgetResponse]:
    if payload.ends_on <= payload.starts_on:
        raise HTTPException(status_code=400, detail="El periodo no es válido")
    templates = (("Necesidades — 50%", Decimal("0.50")), ("Deseos — 30%", Decimal("0.30")), ("Ahorro y deuda — 20%", Decimal("0.20")))
    budgets = [Budget(user_id=current_user.id, name=name, amount=(payload.monthly_income * ratio).quantize(Decimal("0.01")), starts_on=payload.starts_on, ends_on=payload.ends_on) for name, ratio in templates]
    db.add_all(budgets); db.commit()
    return [_budget_view(budget, db) for budget in budgets]

def _goal_view(goal: SavingsGoal) -> SavingsGoalResponse:
    progress = (goal.saved_amount / goal.target_amount * Decimal("100")).quantize(Decimal("0.01")) if goal.target_amount else Decimal("0.00")
    recommended = goal.periodic_contribution
    created_at = goal.created_at or datetime.now(timezone.utc)
    if goal.deadline and goal.deadline.date() > created_at.date():
        months = max(1, (goal.deadline.year - created_at.year) * 12 + goal.deadline.month - created_at.month)
        recommended = ((goal.target_amount - goal.saved_amount) / Decimal(months)).quantize(Decimal("0.01"))
    return SavingsGoalResponse.model_validate(goal).model_copy(update={"progress_percent": progress, "recommended_periodic_contribution": recommended})

@router.post("/goals", response_model=SavingsGoalResponse, status_code=201)
def create_goal(payload: SavingsGoalCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> SavingsGoalResponse:
    goal = SavingsGoal(user_id=current_user.id, **payload.model_dump())
    db.add(goal); db.commit(); db.refresh(goal)
    return _goal_view(goal)

@router.get("/goals", response_model=list[SavingsGoalResponse])
def list_goals(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[SavingsGoalResponse]:
    return [_goal_view(goal) for goal in db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == current_user.id)).all()]

@router.post("/goals/{goal_id}/contributions", response_model=SavingsGoalResponse)
def contribute(goal_id: UUID, payload: SavingsContributionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> SavingsGoalResponse:
    goal = db.scalar(select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id))
    if goal is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    goal.saved_amount += payload.amount
    contribution_values = {"goal_id": goal.id, "user_id": current_user.id, "amount": payload.amount, "note": payload.note}
    if payload.contributed_at is not None:
        contribution_values["contributed_at"] = payload.contributed_at
    contribution = SavingsContribution(**contribution_values)
    db.add(contribution); db.commit(); db.refresh(goal)
    return _goal_view(goal)

@router.get("/goals/{goal_id}/contributions", response_model=list[SavingsContributionResponse])
def list_contributions(goal_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if db.scalar(select(SavingsGoal).where(SavingsGoal.id == goal_id, SavingsGoal.user_id == current_user.id)) is None:
        raise HTTPException(status_code=404, detail="Meta no encontrada")
    return list(db.scalars(select(SavingsContribution).where(SavingsContribution.goal_id == goal_id, SavingsContribution.user_id == current_user.id).order_by(SavingsContribution.contributed_at.desc())))
