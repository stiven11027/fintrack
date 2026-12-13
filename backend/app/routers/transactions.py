from datetime import datetime, timedelta
from decimal import Decimal
import os
from pathlib import Path
from uuid import UUID, uuid4
from fastapi import APIRouter, Depends, File, HTTPException, Query, UploadFile
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..db import get_db
from ..audit import record_action
from ..models import Category, FinancialAccount, RecurringTransaction, Transaction, TransactionAttachment, TransactionSplit, Transfer, User
from ..schemas import (CategoryCreate, CategoryResponse, TransactionCreate,
                       AttachmentResponse, TransactionResponse, TransactionSplitCreate,
                       TransactionSplitResponse, TransferCreate, TransferResponse,
                       RecurringTransactionCreate, RecurringTransactionResponse)
from ..security import get_current_user

router = APIRouter(tags=["transactions"])

DEFAULT_CATEGORIES = {
    "Alimentación": "comida almuerzo cena restaurante mercado supermercado café",
    "Transporte": "taxi bus gasolina gasolina uber transporte parqueadero",
    "Vivienda": "arriendo alquiler vivienda hogar",
    "Educación": "curso universidad colegio libro educación",
    "Tecnología": "computador software tecnología",
    "Entretenimiento": "cine juego concierto entretenimiento",
    "Salud": "médico farmacia salud",
    "Servicios públicos": "agua luz energía internet servicios",
    "Suscripciones": "netflix spotify chatgpt microsoft google suscripción",
    "Compras": "compra tienda ropa",
    "Mascotas": "mascota veterinario",
    "Otros": "",
}
DEFAULT_INCOME_CATEGORIES = ("Salario", "Honorarios", "Ventas", "Comisiones", "Rendimientos", "Bonificaciones", "Otros ingresos")

def _ensure_default_categories(db: Session) -> None:
    if db.scalar(select(Category.id).where(Category.user_id.is_(None)).limit(1)) is not None:
        return
    db.add_all([Category(name=name, kind="expense") for name in DEFAULT_CATEGORIES])
    db.add_all([Category(name=name, kind="income") for name in DEFAULT_INCOME_CATEGORIES])
    db.commit()

def _classify(description: str, kind: str, db: Session) -> Category | None:
    _ensure_default_categories(db)
    lowered = description.lower()
    if kind == "income":
        return db.scalar(select(Category).where(Category.user_id.is_(None), Category.kind == "income", Category.name.ilike("%Otros%")))
    for name, keywords in DEFAULT_CATEGORIES.items():
        if any(keyword in lowered for keyword in keywords.split() if keyword):
            return db.scalar(select(Category).where(Category.user_id.is_(None), Category.name == name, Category.kind == "expense"))
    return db.scalar(select(Category).where(Category.user_id.is_(None), Category.name == "Otros", Category.kind == "expense"))

@router.get("/categories", response_model=list[CategoryResponse])
def list_categories(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[Category]:
    _ensure_default_categories(db)
    return list(db.scalars(select(Category).where(Category.is_active.is_(True), or_(Category.user_id.is_(None), Category.user_id == current_user.id)).order_by(Category.name)))

@router.post("/categories", response_model=CategoryResponse, status_code=201)
def create_category(payload: CategoryCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Category:
    category = Category(user_id=current_user.id, **payload.model_dump())
    db.add(category)
    db.commit()
    db.refresh(category)
    return category

@router.get("/transactions", response_model=list[TransactionResponse])
def list_transactions(
    account_id: str | None = None,
    category_id: str | None = None,
    kind: str | None = Query(default=None, pattern="^(income|expense)$"),
    min_amount: Decimal | None = Query(default=None, ge=0),
    max_amount: Decimal | None = Query(default=None, ge=0),
    from_date: datetime | None = None,
    to_date: datetime | None = None,
    tag: str | None = None,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[Transaction]:
    query = select(Transaction).where(Transaction.user_id == current_user.id)
    if account_id:
        query = query.where(Transaction.account_id == account_id)
    if category_id:
        query = query.where(Transaction.category_id == category_id)
    if kind:
        query = query.where(Transaction.kind == kind)
    if min_amount is not None:
        query = query.where(Transaction.amount >= min_amount)
    if max_amount is not None:
        query = query.where(Transaction.amount <= max_amount)
    if from_date:
        query = query.where(Transaction.occurred_at >= from_date)
    if to_date:
        query = query.where(Transaction.occurred_at <= to_date)
    if tag:
        query = query.where(Transaction.tags.contains(tag))
    return list(db.scalars(query.order_by(Transaction.occurred_at.desc())))

@router.post("/transactions", response_model=TransactionResponse, status_code=201)
def create_transaction(payload: TransactionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Transaction:
    account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)))
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    category = None
    if payload.category_id:
        category = db.scalar(select(Category).where(Category.id == payload.category_id, Category.is_active.is_(True), or_(Category.user_id.is_(None), Category.user_id == current_user.id)))
        if category is None or category.kind != payload.kind:
            raise HTTPException(status_code=400, detail="Categoría inválida para el tipo de movimiento")
    else:
        category = _classify(payload.description, payload.kind, db)
    values = payload.model_dump()
    if values["occurred_at"] is None:
        values.pop("occurred_at")
    transaction = Transaction(user_id=current_user.id, **values)
    if category is not None and values.get("category_id") is None:
        transaction.category_id = category.id
    account.balance += payload.amount if payload.kind == "income" else -payload.amount
    db.add(transaction)
    record_action(db, current_user, "transaction.create", str(transaction.id))
    db.commit()
    db.refresh(transaction)
    return transaction

@router.get("/recurring-transactions", response_model=list[RecurringTransactionResponse])
def list_recurring_transactions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return list(db.scalars(select(RecurringTransaction).where(RecurringTransaction.user_id == current_user.id, RecurringTransaction.active.is_(True)).order_by(RecurringTransaction.next_occurrence)))

@router.post("/recurring-transactions", response_model=RecurringTransactionResponse, status_code=201)
def create_recurring_transaction(payload: RecurringTransactionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)))
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    values = payload.model_dump()
    recurring = RecurringTransaction(user_id=current_user.id, **values)
    db.add(recurring); db.commit(); db.refresh(recurring)
    return recurring

@router.post("/recurring-transactions/{recurring_id}/run", response_model=TransactionResponse, status_code=201)
def run_recurring_transaction(recurring_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    recurring = db.scalar(select(RecurringTransaction).where(RecurringTransaction.id == recurring_id, RecurringTransaction.user_id == current_user.id, RecurringTransaction.active.is_(True)))
    if recurring is None:
        raise HTTPException(status_code=404, detail="Movimiento recurrente no encontrado")
    occurred_at = recurring.next_occurrence
    existing = db.scalar(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.recurring_id == recurring.id, Transaction.occurred_at == occurred_at))
    if existing is not None:
        return existing
    account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == recurring.account_id, FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)))
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    transaction = Transaction(user_id=current_user.id, account_id=recurring.account_id, category_id=recurring.category_id, kind=recurring.kind, amount=recurring.amount, description=recurring.description, occurred_at=occurred_at, tags=recurring.tags, recurring_id=recurring.id)
    account.balance += recurring.amount if recurring.kind == "income" else -recurring.amount
    if recurring.frequency == "daily":
        recurring.next_occurrence = occurred_at + timedelta(days=1)
    elif recurring.frequency == "weekly":
        recurring.next_occurrence = occurred_at + timedelta(days=7)
    elif recurring.frequency == "yearly":
        recurring.next_occurrence = occurred_at.replace(year=occurred_at.year + 1)
    else:
        month = occurred_at.month % 12 + 1
        year = occurred_at.year + (1 if occurred_at.month == 12 else 0)
        recurring.next_occurrence = occurred_at.replace(year=year, month=month)
    db.add(transaction); db.commit(); db.refresh(transaction)
    return transaction

@router.post("/transactions/{transaction_id}/splits", response_model=list[TransactionSplitResponse], status_code=201)
def split_transaction(transaction_id: UUID, payload: list[TransactionSplitCreate], db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    transaction = db.scalar(select(Transaction).where(Transaction.id == transaction_id, Transaction.user_id == current_user.id))
    if transaction is None:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    if not payload or sum((item.amount for item in payload), Decimal("0")) != transaction.amount:
        raise HTTPException(status_code=400, detail="La suma de las divisiones debe coincidir con el movimiento")
    for item in payload:
        if item.category_id:
            category = db.scalar(select(Category).where(Category.id == item.category_id, Category.is_active.is_(True), or_(Category.user_id.is_(None), Category.user_id == current_user.id)))
            if category is None or category.kind != transaction.kind:
                raise HTTPException(status_code=400, detail="Categoría inválida para la división")
    rows = [TransactionSplit(user_id=current_user.id, transaction_id=transaction.id, **item.model_dump()) for item in payload]
    db.add_all(rows); db.commit()
    for row in rows:
        db.refresh(row)
    return rows

@router.get("/transactions/{transaction_id}/attachments", response_model=list[AttachmentResponse])
def list_attachments(transaction_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if db.scalar(select(Transaction.id).where(Transaction.id == transaction_id, Transaction.user_id == current_user.id)) is None:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    return list(db.scalars(select(TransactionAttachment).where(TransactionAttachment.transaction_id == transaction_id, TransactionAttachment.user_id == current_user.id).order_by(TransactionAttachment.created_at.desc())))

@router.post("/transactions/{transaction_id}/attachments", response_model=AttachmentResponse, status_code=201)
async def attach_file(transaction_id: UUID, file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    if file.content_type not in {"image/jpeg", "image/png", "application/pdf"}:
        raise HTTPException(status_code=415, detail="Formato no soportado")
    if db.scalar(select(Transaction.id).where(Transaction.id == transaction_id, Transaction.user_id == current_user.id)) is None:
        raise HTTPException(status_code=404, detail="Movimiento no encontrado")
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB")
    attachment_id = uuid4()
    suffix = Path(file.filename or "attachment").suffix.lower() or ".bin"
    storage_dir = Path(os.getenv("FINTRACK_STORAGE_DIR", "storage")) / "attachments"
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / f"{attachment_id}{suffix}").write_bytes(content)
    storage_key = str(Path("attachments") / f"{attachment_id}{suffix}")
    attachment = TransactionAttachment(id=attachment_id, user_id=current_user.id, transaction_id=transaction_id, filename=file.filename or "attachment", content_type=file.content_type, storage_key=storage_key)
    db.add(attachment); db.commit(); db.refresh(attachment)
    return attachment

@router.post("/transfers", response_model=TransferResponse, status_code=201)
def create_transfer(payload: TransferCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Transfer:
    if payload.source_account_id == payload.destination_account_id:
        raise HTTPException(status_code=400, detail="Las cuentas de origen y destino deben ser distintas")
    accounts = list(db.scalars(select(FinancialAccount).where(FinancialAccount.id.in_([payload.source_account_id, payload.destination_account_id]), FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))))
    by_id = {account.id: account for account in accounts}
    source = by_id.get(payload.source_account_id)
    destination = by_id.get(payload.destination_account_id)
    if source is None or destination is None:
        raise HTTPException(status_code=404, detail="Cuenta de transferencia no encontrada")
    if source.balance < payload.amount:
        raise HTTPException(status_code=400, detail="Saldo insuficiente")
    source.balance -= payload.amount
    destination.balance += payload.amount
    values = payload.model_dump()
    if values["occurred_at"] is None:
        values.pop("occurred_at")
    transfer = Transfer(user_id=current_user.id, **values)
    db.add(transfer)
    record_action(db, current_user, "transfer.create", str(transfer.id))
    db.commit()
    db.refresh(transfer)
    return transfer
