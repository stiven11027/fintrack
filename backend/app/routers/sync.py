import json
from datetime import datetime
from decimal import Decimal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import FinancialAccount, SyncOperation, Transaction, Transfer, User
from ..schemas import SyncBatchRequest, SyncBatchResponse, SyncOperationResponse
from ..security import get_current_user

router = APIRouter(prefix="/sync", tags=["sync"])

@router.post("", response_model=SyncBatchResponse)
def synchronize(payload: SyncBatchRequest, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> SyncBatchResponse:
    results: list[SyncOperationResponse] = []
    for operation in payload.operations:
        existing = db.scalar(select(SyncOperation).where(SyncOperation.idempotency_key == operation.idempotency_key, SyncOperation.user_id == current_user.id))
        if existing is not None:
            results.append(SyncOperationResponse(idempotency_key=operation.idempotency_key, status="already_applied", result_id=existing.result_id))
            continue
        data = operation.payload
        try:
            if operation.operation_kind == "transaction":
                account_id = UUID(data["account_id"])
                account = db.scalar(select(FinancialAccount).where(FinancialAccount.id == account_id, FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True)))
                if account is None:
                    raise ValueError("Cuenta no encontrada")
                amount = Decimal(str(data["amount"]))
                if amount <= 0 or data["kind"] not in {"income", "expense"}:
                    raise ValueError("Movimiento inválido")
                transaction = Transaction(user_id=current_user.id, account_id=account_id, category_id=UUID(data["category_id"]) if data.get("category_id") else None, kind=data["kind"], amount=amount, description=str(data["description"])[:240], occurred_at=datetime.fromisoformat(data["occurred_at"]) if data.get("occurred_at") else None, tags=data.get("tags"))
                account.balance += amount if transaction.kind == "income" else -amount
                db.add(transaction); db.flush(); result_id = transaction.id
            else:
                source_id, destination_id = UUID(data["source_account_id"]), UUID(data["destination_account_id"])
                if source_id == destination_id:
                    raise ValueError("Las cuentas deben ser distintas")
                accounts = {row.id: row for row in db.scalars(select(FinancialAccount).where(FinancialAccount.id.in_([source_id, destination_id]), FinancialAccount.user_id == current_user.id, FinancialAccount.is_active.is_(True))).all()}
                source, destination = accounts.get(source_id), accounts.get(destination_id)
                amount = Decimal(str(data["amount"]))
                if source is None or destination is None or amount <= 0 or source.balance < amount:
                    raise ValueError("Transferencia inválida")
                source.balance -= amount; destination.balance += amount
                transfer = Transfer(user_id=current_user.id, source_account_id=source_id, destination_account_id=destination_id, amount=amount, description=str(data.get("description", "Transferencia"))[:240], occurred_at=datetime.fromisoformat(data["occurred_at"]) if data.get("occurred_at") else None)
                db.add(transfer); db.flush(); result_id = transfer.id
        except (KeyError, TypeError, ValueError) as exc:
            db.rollback()
            raise HTTPException(status_code=400, detail=f"Operación de sincronización inválida: {exc}")
        db.add(SyncOperation(user_id=current_user.id, idempotency_key=operation.idempotency_key, operation_kind=operation.operation_kind, payload=json.dumps(data, default=str), result_id=result_id))
        results.append(SyncOperationResponse(idempotency_key=operation.idempotency_key, status="applied", result_id=result_id))
    db.commit()
    return SyncBatchResponse(results=results)
