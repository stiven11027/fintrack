from decimal import Decimal, ROUND_HALF_UP
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Debt, DebtPayment, User
from ..schemas import (AmortizationRequest, AmortizationResponse, AmortizationRow,
                       DebtCreate, DebtPaymentCreate, DebtPaymentResponse, DebtResponse)
from ..security import get_current_user

router = APIRouter(prefix="/debts", tags=["debts"])
CENT = Decimal("0.01")

def _annual_effective(monthly_rate_percent: Decimal) -> Decimal:
    monthly = monthly_rate_percent / Decimal("100")
    return ((((Decimal("1") + monthly) ** 12) - Decimal("1")) * Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)

def _debt_view(debt: Debt) -> DebtResponse:
    return DebtResponse.model_validate(debt).model_copy(update={"annual_effective_rate_percent": _annual_effective(debt.monthly_rate_percent)})

@router.post("", response_model=DebtResponse, status_code=201)
def create_debt(payload: DebtCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> DebtResponse:
    debt = Debt(user_id=current_user.id, outstanding_amount=payload.initial_amount, **payload.model_dump())
    db.add(debt); db.commit(); db.refresh(debt)
    return _debt_view(debt)

@router.get("", response_model=list[DebtResponse])
def list_debts(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[DebtResponse]:
    return [_debt_view(debt) for debt in db.scalars(select(Debt).where(Debt.user_id == current_user.id).order_by(Debt.due_date)).all()]

@router.post("/{debt_id}/payments", response_model=DebtPaymentResponse, status_code=201)
def pay_debt(debt_id: UUID, payload: DebtPaymentCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> DebtPayment:
    debt = db.scalar(select(Debt).where(Debt.id == debt_id, Debt.user_id == current_user.id, Debt.status == "active"))
    if debt is None:
        raise HTTPException(status_code=404, detail="Deuda activa no encontrada")
    amount = min(payload.amount, debt.outstanding_amount).quantize(CENT)
    interest = (debt.outstanding_amount * debt.monthly_rate_percent / Decimal("100")).quantize(CENT, rounding=ROUND_HALF_UP)
    principal = max(Decimal("0.00"), amount - interest).quantize(CENT)
    debt.outstanding_amount = max(Decimal("0.00"), debt.outstanding_amount - principal).quantize(CENT)
    if debt.outstanding_amount == Decimal("0.00"):
        debt.status = "paid"
    payment = DebtPayment(debt_id=debt.id, user_id=current_user.id, amount=amount, principal_amount=principal, interest_amount=min(interest, amount))
    db.add(payment); db.commit(); db.refresh(payment)
    return payment

@router.post("/simulate", response_model=AmortizationResponse)
def simulate(payload: AmortizationRequest) -> AmortizationResponse:
    balance = payload.principal.quantize(CENT)
    monthly_rate = payload.monthly_rate_percent / Decimal("100")
    payment = (payload.monthly_payment + payload.extra_payment).quantize(CENT)
    rows: list[AmortizationRow] = []
    total_interest = Decimal("0.00")
    while balance > Decimal("0.00") and len(rows) < 600:
        interest = (balance * monthly_rate).quantize(CENT, rounding=ROUND_HALF_UP)
        principal = min(balance, max(Decimal("0.00"), payment - interest)).quantize(CENT)
        actual_payment = (interest + principal).quantize(CENT)
        if principal == Decimal("0.00"):
            raise HTTPException(status_code=400, detail="La cuota no cubre los intereses mensuales")
        balance = (balance - principal).quantize(CENT)
        total_interest += interest
        rows.append(AmortizationRow(installment=len(rows) + 1, payment=actual_payment, interest=interest, principal=principal, balance=balance))
    return AmortizationResponse(estimated_installments=len(rows), total_interest=total_interest, schedule=rows)
