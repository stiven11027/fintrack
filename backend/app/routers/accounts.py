from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import FinancialAccount, FinancialInstitution, User
from ..schemas import AccountCreate, AccountResponse, AccountUpdate, InstitutionResponse
from ..security import get_current_user

router = APIRouter(prefix="/accounts", tags=["accounts"])

COLOMBIAN_INSTITUTIONS = (
    "Bancolombia", "Nequi", "Daviplata", "Nu", "Davivienda",
    "Banco de Bogotá", "BBVA", "Banco Caja Social", "Lulo Bank", "RappiPay",
)

@router.get("/institutions", response_model=list[InstitutionResponse])
def list_institutions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[FinancialInstitution]:
    existing = list(db.scalars(select(FinancialInstitution).order_by(FinancialInstitution.name)))
    if not existing:
        db.add_all([FinancialInstitution(name=name) for name in COLOMBIAN_INSTITUTIONS])
        db.commit()
        existing = list(db.scalars(select(FinancialInstitution).order_by(FinancialInstitution.name)))
    return existing

@router.get("", response_model=list[AccountResponse])
def list_accounts(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[FinancialAccount]:
    return list(db.scalars(select(FinancialAccount).where(FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))))

@router.post("", response_model=AccountResponse, status_code=201)
def create_account(payload: AccountCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> FinancialAccount:
    account = FinancialAccount(user_id=current_user.id, **payload.model_dump())
    db.add(account); db.commit(); db.refresh(account)
    return account

@router.put("/{account_id}", response_model=AccountResponse)
def update_account(account_id: UUID, payload: AccountUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> FinancialAccount:
    account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == account_id, FinancialAccount.user_id == current_user.id))
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(account, key, value)
    db.commit(); db.refresh(account)
    return account

@router.delete("/{account_id}", response_model=AccountResponse)
def archive_account(account_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> FinancialAccount:
    account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == account_id, FinancialAccount.user_id == current_user.id))
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    account.is_active = False
    db.commit(); db.refresh(account)
    return account

