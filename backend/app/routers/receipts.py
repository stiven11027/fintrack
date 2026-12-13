import io
import os
import re
import shutil
from pathlib import Path
from uuid import UUID, uuid4
from datetime import datetime
from decimal import Decimal, InvalidOperation
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from PIL import Image
from pypdf import PdfReader
import pytesseract
from sqlalchemy import or_
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Category, FinancialAccount, Receipt, Transaction, User
from ..schemas import ReceiptConfirm, ReceiptResponse, TransactionResponse
from ..security import get_current_user

router = APIRouter(prefix="/receipts", tags=["receipts"])
ALLOWED = {"image/jpeg", "image/png", "application/pdf"}
MAX_BYTES = 10 * 1024 * 1024

def _configure_tesseract() -> None:
    if shutil.which("tesseract") is None:
        windows_path = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
        if os.path.exists(windows_path):
            pytesseract.pytesseract.tesseract_cmd = windows_path

def _parse_money(text: str) -> Decimal | None:
    matches = re.findall(r"(?:total|total\s+a\s+pagar|importe)[^\d]{0,15}([\d.,]+)", text, flags=re.IGNORECASE)
    if not matches:
        return None
    raw = matches[-1].strip()
    try:
        if "," in raw and "." in raw:
            normalized = raw.replace(".", "").replace(",", ".")
        elif "," in raw and len(raw.rsplit(",", 1)[-1]) == 2:
            normalized = raw.replace(".", "").replace(",", ".")
        else:
            normalized = raw.replace(",", "").replace(".", "")
        return Decimal(normalized).quantize(Decimal("0.01"))
    except InvalidOperation:
        return None

def _parse_date(text: str) -> datetime | None:
    match = re.search(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{2,4})\b", text)
    if not match:
        return None
    day, month, year = (int(value) for value in match.groups())
    if year < 100: year += 2000
    try: return datetime(year, month, day)
    except ValueError: return None

@router.post("/scan", response_model=ReceiptResponse, status_code=201)
async def scan_receipt(file: UploadFile = File(...), db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Receipt:
    if file.content_type not in ALLOWED:
        raise HTTPException(status_code=415, detail="Formato no soportado. Usa JPG, PNG o PDF")
    content = await file.read()
    if len(content) > MAX_BYTES:
        raise HTTPException(status_code=413, detail="El archivo supera el límite de 10 MB")
    try:
        if file.content_type == "application/pdf":
            reader = PdfReader(io.BytesIO(content))
            text = "\n".join(page.extract_text() or "" for page in reader.pages)
        else:
            _configure_tesseract()
            text = pytesseract.image_to_string(Image.open(io.BytesIO(content)), lang="eng")
    except Exception as exc:
        raise HTTPException(status_code=422, detail=f"No se pudo procesar el recibo: {exc}")
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    receipt_id = uuid4()
    storage_dir = Path(os.getenv("FINTRACK_STORAGE_DIR", "storage")) / "receipts"
    storage_dir.mkdir(parents=True, exist_ok=True)
    suffix = Path(file.filename or "receipt").suffix.lower() or ".bin"
    storage_key = str(Path("receipts") / f"{receipt_id}{suffix}")
    (storage_dir / f"{receipt_id}{suffix}").write_bytes(content)
    receipt = Receipt(id=receipt_id, user_id=current_user.id, filename=file.filename or "receipt", content_type=file.content_type, raw_text=text, merchant_name=lines[0][:160] if lines else None, receipt_date=_parse_date(text), total_amount=_parse_money(text), suggested_category="Otros", status="review", storage_key=storage_key)
    db.add(receipt); db.commit(); db.refresh(receipt)
    return receipt

@router.post("/{receipt_id}/confirm", response_model=TransactionResponse, status_code=201)
def confirm_receipt(receipt_id: UUID, payload: ReceiptConfirm, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Transaction:
    receipt = db.query(Receipt).filter(Receipt.id == receipt_id, Receipt.user_id == current_user.id).first()
    if receipt is None:
        raise HTTPException(status_code=404, detail="Recibo no encontrado")
    if receipt.status == "approved":
        raise HTTPException(status_code=409, detail="El recibo ya fue confirmado")
    account = db.query(FinancialAccount).filter(FinancialAccount.id == payload.account_id, FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)).first()
    if account is None:
        raise HTTPException(status_code=404, detail="Cuenta no encontrada")
    if payload.category_id:
        category = db.query(Category).filter(Category.id == payload.category_id, Category.is_active.is_(True), or_(Category.user_id.is_(None), Category.user_id == current_user.id)).first()
        if category is None or category.kind != "expense":
            raise HTTPException(status_code=400, detail="Categoría inválida")
    amount = payload.amount or receipt.total_amount
    if amount is None:
        raise HTTPException(status_code=400, detail="Debes indicar el valor del recibo")
    transaction = Transaction(user_id=current_user.id, account_id=account.id, category_id=payload.category_id, kind="expense", amount=amount, description=payload.description, occurred_at=receipt.receipt_date, tags="receipt")
    account.balance -= amount
    receipt.status = "approved"
    db.add(transaction); db.commit(); db.refresh(transaction)
    return transaction
