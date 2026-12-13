import csv
import io
import json
from datetime import datetime
from decimal import Decimal, InvalidOperation
from uuid import UUID
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from openpyxl import load_workbook
from pypdf import PdfReader
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Category, FinancialAccount, ImportBatch, Transaction, User
from ..schemas import CsvImportRequest, ImportCommitResponse, ImportPreviewResponse
from ..security import get_current_user

router = APIRouter(prefix="/imports", tags=["imports"])
REQUIRED = {"account_id", "kind", "amount", "description", "occurred_at"}

def _signature(row: dict) -> tuple:
    return (row["account_id"], row["kind"], row["amount"], row["description"], row["occurred_at"])

def _parse(payload: str, db: Session, user: User) -> tuple[list[dict], int, list[str]]:
    reader = csv.DictReader(io.StringIO(payload))
    headers = set(reader.fieldnames or [])
    if not REQUIRED.issubset(headers):
        return [], 0, [f"Faltan columnas: {', '.join(sorted(REQUIRED - headers))}"]
    accounts = {str(account.id): account for account in db.scalars(select(FinancialAccount).where(FinancialAccount.user_id == user.id, FinancialAccount.is_active.is_(True))).all()}
    category_ids = {str(category.id): category for category in db.scalars(select(Category).where(Category.user_id == user.id)).all()}
    existing = {_signature({"account_id": str(row.account_id), "kind": row.kind, "amount": str(row.amount), "description": row.description, "occurred_at": row.occurred_at.isoformat() if row.occurred_at else ""}) for row in db.scalars(select(Transaction).where(Transaction.user_id == user.id)).all()}
    valid: list[dict] = []; duplicates = 0; errors: list[str] = []
    for number, raw in enumerate(reader, 2):
        try:
            account_id = raw.get("account_id", "").strip()
            if account_id not in accounts: raise ValueError("cuenta no pertenece al usuario")
            kind = raw.get("kind", "").strip()
            if kind not in {"income", "expense"}: raise ValueError("kind debe ser income o expense")
            amount = Decimal(raw.get("amount", "").strip()).quantize(Decimal("0.01"))
            if amount <= 0: raise ValueError("amount debe ser positivo")
            description = raw.get("description", "").strip()
            if not description: raise ValueError("description es obligatorio")
            occurred = datetime.fromisoformat(raw.get("occurred_at", "").strip().replace("Z", "+00:00"))
            category_id = raw.get("category_id", "").strip() or None
            if category_id and category_id not in category_ids: raise ValueError("categoría no pertenece al usuario")
            row = {"account_id": account_id, "category_id": category_id, "kind": kind, "amount": str(amount), "description": description, "occurred_at": occurred.isoformat(), "tags": raw.get("tags", "").strip() or None}
            if _signature(row) in existing:
                duplicates += 1
            else:
                valid.append(row); existing.add(_signature(row))
        except (InvalidOperation, ValueError) as exc:
            errors.append(f"Fila {number}: {exc}")
    return valid, duplicates, errors

@router.post("/csv/preview", response_model=ImportPreviewResponse, status_code=201)
def preview(payload: CsvImportRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> ImportPreviewResponse:
    valid, duplicates, errors = _parse(payload.csv_data, db, current_user)
    batch = ImportBatch(user_id=current_user.id, source="csv", row_count=len(valid), payload=json.dumps(valid))
    db.add(batch); db.commit(); db.refresh(batch)
    return ImportPreviewResponse(batch_id=batch.id, status=batch.status, valid_rows=len(valid), duplicate_rows=duplicates, errors=errors, preview=valid[:20])

async def _uploaded_text(file: UploadFile, source: str) -> str:
    content = await file.read()
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB")
    if source == "xlsx":
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            raise HTTPException(status_code=422, detail="El Excel no contiene filas")
        return "\n".join(",".join("" if value is None else str(value) for value in row) for row in rows)
    try:
        return "\n".join((page.extract_text() or "") for page in PdfReader(io.BytesIO(content)).pages)
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"No se pudo leer el PDF: {exc}")

async def _preview_uploaded(file: UploadFile, source: str, db: Session, current_user: User) -> ImportPreviewResponse:
    text = await _uploaded_text(file, source)
    valid, duplicates, errors = _parse(text, db, current_user)
    batch = ImportBatch(user_id=current_user.id, source=source, row_count=len(valid), payload=json.dumps(valid))
    db.add(batch); db.commit(); db.refresh(batch)
    return ImportPreviewResponse(batch_id=batch.id, status=batch.status, valid_rows=len(valid), duplicate_rows=duplicates, errors=errors, preview=valid[:20])

@router.post("/xlsx/preview", response_model=ImportPreviewResponse, status_code=201)
async def preview_xlsx(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> ImportPreviewResponse:
    if file.content_type not in {"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.ms-excel"}:
        raise HTTPException(status_code=415, detail="Usa un archivo Excel XLSX")
    return await _preview_uploaded(file, "xlsx", db, current_user)

@router.post("/pdf/preview", response_model=ImportPreviewResponse, status_code=201)
async def preview_pdf(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> ImportPreviewResponse:
    if file.content_type != "application/pdf":
        raise HTTPException(status_code=415, detail="Usa un extracto PDF")
    return await _preview_uploaded(file, "pdf", db, current_user)

@router.post("/{batch_id}/commit", response_model=ImportCommitResponse)
def commit(batch_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> ImportCommitResponse:
    batch = db.scalar(select(ImportBatch).where(ImportBatch.id == batch_id, ImportBatch.user_id == current_user.id))
    if batch is None: raise HTTPException(status_code=404, detail="Importación no encontrada")
    if batch.status != "pending": raise HTTPException(status_code=409, detail="La importación ya fue procesada")
    rows = json.loads(batch.payload)
    accounts = {str(account.id): account for account in db.scalars(select(FinancialAccount).where(FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))).all()}
    existing = {_signature({"account_id": str(row.account_id), "kind": row.kind, "amount": str(row.amount), "description": row.description, "occurred_at": row.occurred_at.isoformat() if row.occurred_at else ""}) for row in db.scalars(select(Transaction).where(Transaction.user_id == current_user.id)).all()}
    imported = 0; skipped = 0
    for row in rows:
        if _signature(row) in existing: skipped += 1; continue
        account = accounts[row["account_id"]]; amount = Decimal(row["amount"]); occurred = datetime.fromisoformat(row["occurred_at"])
        account.balance += amount if row["kind"] == "income" else -amount
        db.add(Transaction(user_id=current_user.id, account_id=account.id, category_id=row["category_id"], kind=row["kind"], amount=amount, description=row["description"], occurred_at=occurred, tags=row["tags"]))
        existing.add(_signature(row)); imported += 1
    batch.status = "committed"; db.commit()
    return ImportCommitResponse(batch_id=batch.id, imported_rows=imported, skipped_duplicates=skipped, status=batch.status)
