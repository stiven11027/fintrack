import csv
import io
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Transaction, User
from ..security import get_current_user

router = APIRouter(prefix="/reports", tags=["reports"])

def _range(start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
    start = start or datetime(datetime.now(timezone.utc).year, 1, 1, tzinfo=timezone.utc)
    end = end or datetime.now(timezone.utc)
    return start, end

@router.get("/summary")
def summary(start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    start, end = _range(start, end)
    rows = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.occurred_at >= start, Transaction.occurred_at <= end).order_by(Transaction.occurred_at)).all()
    income = sum((row.amount for row in rows if row.kind == "income"), Decimal("0.00"))
    expenses = sum((row.amount for row in rows if row.kind == "expense"), Decimal("0.00"))
    by_category: dict[str, Decimal] = {}
    for row in rows:
        if row.kind == "expense":
            key = str(row.category_id or "uncategorized")
            by_category[key] = by_category.get(key, Decimal("0.00")) + row.amount
    return {"start": start, "end": end, "income": income, "expenses": expenses, "net_cash_flow": income - expenses, "expense_by_category": by_category, "transaction_count": len(rows)}

@router.get("/transactions.csv")
def export_transactions(start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> StreamingResponse:
    start, end = _range(start, end)
    rows = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.occurred_at >= start, Transaction.occurred_at <= end).order_by(Transaction.occurred_at)).all()
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["id", "kind", "amount", "description", "account_id", "category_id", "occurred_at", "tags"])
    for row in rows:
        writer.writerow([row.id, row.kind, row.amount, row.description, row.account_id, row.category_id or "", row.occurred_at.isoformat() if row.occurred_at else "", row.tags or ""])
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]), media_type="text/csv", headers={"Content-Disposition": "attachment; filename=fintrack-transactions.csv"})

def _report_rows(start: datetime | None, end: datetime | None, db: Session, user: User) -> list[Transaction]:
    start, end = _range(start, end)
    return list(db.scalars(select(Transaction).where(Transaction.user_id == user.id, Transaction.occurred_at >= start, Transaction.occurred_at <= end).order_by(Transaction.occurred_at)).all())

@router.get("/transactions.xlsx")
def export_transactions_xlsx(start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> StreamingResponse:
    workbook = Workbook(write_only=True)
    sheet = workbook.create_sheet("Movimientos")
    sheet.append(["ID", "Tipo", "Valor", "Descripción", "Cuenta", "Categoría", "Fecha", "Etiquetas"])
    for row in _report_rows(start, end, db, current_user):
        sheet.append([str(row.id), row.kind, str(row.amount), row.description, str(row.account_id), str(row.category_id or ""), row.occurred_at.isoformat() if row.occurred_at else "", row.tags or ""])
    stream = io.BytesIO(); workbook.save(stream); stream.seek(0)
    return StreamingResponse(stream, media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers={"Content-Disposition": "attachment; filename=fintrack-transactions.xlsx"})

@router.get("/transactions.pdf")
def export_transactions_pdf(start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> StreamingResponse:
    stream = io.BytesIO()
    document = SimpleDocTemplate(stream, pagesize=letter, rightMargin=0.45 * inch, leftMargin=0.45 * inch, topMargin=0.5 * inch, bottomMargin=0.5 * inch, title="FinTrack - Movimientos")
    styles = getSampleStyleSheet()
    rows = _report_rows(start, end, db, current_user)
    data = [["Tipo", "Valor COP", "Descripción", "Fecha"]]
    data.extend([[row.kind, str(row.amount), row.description, row.occurred_at.strftime("%d/%m/%Y") if row.occurred_at else ""] for row in rows])
    table = Table(data, colWidths=[0.8 * inch, 1.0 * inch, 3.5 * inch, 1.0 * inch], repeatRows=1)
    table.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#10B981")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white), ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)]))
    document.build([Paragraph("FinTrack — Reporte de movimientos", styles["Title"]), table])
    stream.seek(0)
    return StreamingResponse(stream, media_type="application/pdf", headers={"Content-Disposition": "attachment; filename=fintrack-transactions.pdf"})
