import os
from pathlib import Path
from uuid import uuid4
from fastapi import APIRouter, Depends, File, HTTPException, Response, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import (Budget, Debt, FinancialAccount, Reminder, SavingsGoal,
                      Subscription, Transaction, User, UserSettings)
from ..schemas import (TwoFactorCode, TwoFactorSetupResponse, UserResponse,
                       UserSettingsResponse, UserSettingsUpdate, ProfileUpdate)
from ..security import generate_totp_secret, verify_totp
from ..security import get_current_user

router = APIRouter(prefix="/users", tags=["users"])

@router.get("/me", response_model=UserResponse)
def me(current_user: User = Depends(get_current_user)) -> User:
    return current_user

@router.put("/me/profile", response_model=UserResponse)
def update_profile(payload: ProfileUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> User:
    for key, value in payload.model_dump(exclude_unset=True).items():
        setattr(current_user, key, value)
    db.commit(); db.refresh(current_user)
    return current_user

@router.post("/me/profile-photo", response_model=UserResponse)
async def upload_profile_photo(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> User:
    if file.content_type not in {"image/jpeg", "image/png", "image/webp"}:
        raise HTTPException(status_code=415, detail="La foto debe ser JPG, PNG o WebP")
    content = await file.read()
    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="La foto supera el límite de 5 MB")
    suffix = Path(file.filename or "profile").suffix.lower() or ".jpg"
    photo_id = uuid4()
    storage_dir = Path(os.getenv("FINTRACK_STORAGE_DIR", "storage")) / "profiles"
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / f"{photo_id}{suffix}").write_bytes(content)
    current_user.profile_photo_url = f"profiles/{photo_id}{suffix}"
    db.commit(); db.refresh(current_user)
    return current_user

@router.get("/me/settings", response_model=UserSettingsResponse)
def get_settings(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> UserSettings:
    settings = db.get(UserSettings, current_user.id)
    if settings is None:
        settings = UserSettings(user_id=current_user.id)
        db.add(settings); db.commit(); db.refresh(settings)
    return settings

@router.put("/me/settings", response_model=UserSettingsResponse)
def update_settings(payload: UserSettingsUpdate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> UserSettings:
    settings = db.get(UserSettings, current_user.id)
    if settings is None:
        settings = UserSettings(user_id=current_user.id)
        db.add(settings)
    for key, value in payload.model_dump().items():
        setattr(settings, key, value)
    db.commit(); db.refresh(settings)
    return settings

@router.get("/me/export")
def export_personal_data(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    accounts = db.scalars(select(FinancialAccount).where(FinancialAccount.user_id == current_user.id)).all()
    transactions = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()
    budgets = db.scalars(select(Budget).where(Budget.user_id == current_user.id)).all()
    goals = db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == current_user.id)).all()
    debts = db.scalars(select(Debt).where(Debt.user_id == current_user.id)).all()
    subscriptions = db.scalars(select(Subscription).where(Subscription.user_id == current_user.id)).all()
    reminders = db.scalars(select(Reminder).where(Reminder.user_id == current_user.id)).all()
    return {
        "user": {"id": str(current_user.id), "email": current_user.email, "full_name": current_user.full_name},
        "accounts": [{"id": str(row.id), "name": row.name, "institution_name": row.institution_name, "balance": str(row.balance), "currency": row.currency} for row in accounts],
        "transactions": [{"id": str(row.id), "kind": row.kind, "amount": str(row.amount), "description": row.description, "occurred_at": row.occurred_at} for row in transactions],
        "budgets": [{"id": str(row.id), "name": row.name, "amount": str(row.amount), "starts_on": row.starts_on, "ends_on": row.ends_on} for row in budgets],
        "goals": [{"id": str(row.id), "name": row.name, "target_amount": str(row.target_amount), "saved_amount": str(row.saved_amount)} for row in goals],
        "debts": [{"id": str(row.id), "creditor": row.creditor, "outstanding_amount": str(row.outstanding_amount), "status": row.status} for row in debts],
        "subscriptions": [{"id": str(row.id), "name": row.name, "amount": str(row.amount), "next_renewal": row.next_renewal} for row in subscriptions],
        "reminders": [{"id": str(row.id), "title": row.title, "due_at": row.due_at, "completed": row.completed} for row in reminders],
    }

@router.delete("/me", status_code=status.HTTP_204_NO_CONTENT)
def delete_account(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Response:
    db.delete(current_user)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)

@router.post("/me/2fa/setup", response_model=TwoFactorSetupResponse)
def setup_2fa(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> TwoFactorSetupResponse:
    secret = generate_totp_secret()
    current_user.two_factor_secret = secret
    current_user.two_factor_enabled = False
    db.commit()
    uri = f"otpauth://totp/FinTrack:{current_user.email}?secret={secret}&issuer=FinTrack"
    return TwoFactorSetupResponse(enabled=False, secret=secret, otpauth_uri=uri)

@router.post("/me/2fa/enable", response_model=UserResponse)
def enable_2fa(payload: TwoFactorCode, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> User:
    if current_user.two_factor_secret is None or not verify_totp(current_user.two_factor_secret, payload.code):
        raise HTTPException(status_code=400, detail="Código 2FA inválido")
    current_user.two_factor_enabled = True
    db.commit(); db.refresh(current_user)
    return current_user

@router.post("/me/2fa/disable", response_model=UserResponse)
def disable_2fa(payload: TwoFactorCode, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> User:
    if not current_user.two_factor_enabled or current_user.two_factor_secret is None or not verify_totp(current_user.two_factor_secret, payload.code):
        raise HTTPException(status_code=400, detail="Código 2FA inválido")
    current_user.two_factor_enabled = False
    current_user.two_factor_secret = None
    db.commit(); db.refresh(current_user)
    return current_user

