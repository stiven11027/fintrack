import json
from datetime import datetime, timezone
from decimal import Decimal
from urllib import request as urllib_request
from urllib.error import URLError
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..config import get_settings
from ..db import get_db
from ..models import AiConversation, AiMessage, Category, Debt, SavingsGoal, Subscription, Transaction, User
from ..schemas import AiConversationResponse, AiMessageResponse, AiQuery, AiResponse
from ..security import get_current_user

router = APIRouter(prefix="/ai", tags=["ai"])

def _metrics(db: Session, user_id) -> tuple[Decimal, Decimal, dict[str, Decimal]]:
    now = datetime.now(timezone.utc)
    start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    rows = db.scalars(select(Transaction).where(Transaction.user_id == user_id, Transaction.occurred_at >= start)).all()
    income = sum((row.amount for row in rows if row.kind == "income"), Decimal("0.00"))
    expenses = sum((row.amount for row in rows if row.kind == "expense"), Decimal("0.00"))
    category_ids = {row.category_id for row in rows if row.category_id}
    categories = {category.id: category.name for category in db.scalars(select(Category).where(Category.id.in_(category_ids))).all()} if category_ids else {}
    by_category: dict[str, Decimal] = {}
    for row in rows:
        if row.kind == "expense":
            name = categories.get(row.category_id, "Sin categoría")
            by_category[name] = by_category.get(name, Decimal("0.00")) + row.amount
    return income, expenses, by_category

def _openai_answer(question: str, income: Decimal, expenses: Decimal, by_category: dict[str, Decimal]) -> str | None:
    settings = get_settings()
    if not settings.openai_api_key:
        return None
    prompt = (
        "Responde en español de Colombia, de forma educativa y breve. Usa solamente estos agregados "
        "financieros anonimizados del usuario y no inventes cifras. No ejecutes acciones. "
        f"Ingresos del mes: {income}; gastos del mes: {expenses}; gastos por categoría: {by_category}. "
        f"Pregunta: {question}"
    )
    body = json.dumps({"model": settings.openai_model, "input": prompt}).encode("utf-8")
    req = urllib_request.Request(
        "https://api.openai.com/v1/responses",
        data=body,
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {settings.openai_api_key}"},
        method="POST",
    )
    try:
        with urllib_request.urlopen(req, timeout=12) as response:
            payload = json.loads(response.read().decode("utf-8"))
        if isinstance(payload.get("output_text"), str):
            return payload["output_text"]
        for item in payload.get("output", []):
            for content in item.get("content", []):
                if isinstance(content.get("text"), str):
                    return content["text"]
    except (OSError, URLError, ValueError, KeyError):
        return None
    return None

@router.post("/ask", response_model=AiResponse)
def ask(payload: AiQuery, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> AiResponse:
    income, expenses, by_category = _metrics(db, current_user.id)
    question = payload.question.lower()
    if "categor" in question or "más" in question:
        top = max(by_category.items(), key=lambda item: item[1], default=("Sin gastos", Decimal("0.00")))
        answer = f"Este mes, tu categoría con mayor gasto es {top[0]} por $ {top[1]} COP."
    elif "ingreso" in question:
        answer = f"Este mes registras ingresos por $ {income} COP."
    elif "ahorr" in question or "meta" in question:
        goal = db.scalar(select(SavingsGoal).where(SavingsGoal.user_id == current_user.id).order_by(SavingsGoal.deadline))
        if goal is None:
            answer = "Aún no tienes metas de ahorro registradas."
        else:
            remaining = max(Decimal("0"), goal.target_amount - goal.saved_amount)
            contribution = goal.periodic_contribution or Decimal("0")
            months = (remaining / contribution).quantize(Decimal("1")) if contribution else Decimal("0")
            answer = f"Para {goal.name} te faltan $ {remaining} COP. Con tu aporte actual, la estimación es de {months} periodos." if contribution else f"Para {goal.name} te faltan $ {remaining} COP; define un aporte periódico para proyectarla."
    elif "deuda" in question or "pagar" in question:
        debts = db.scalars(select(Debt).where(Debt.user_id == current_user.id, Debt.status == "active")).all()
        total_debt = sum((debt.outstanding_amount for debt in debts), Decimal("0"))
        answer = f"Tus deudas activas suman $ {total_debt} COP. La fecha final depende de la tasa, cuota y abonos extraordinarios registrados."
    elif "suscrip" in question:
        subscriptions = db.scalars(select(Subscription).where(Subscription.user_id == current_user.id, Subscription.active.is_(True))).all()
        monthly = sum((item.amount if item.frequency == "monthly" else item.amount / Decimal("12") if item.frequency == "yearly" else item.amount * Decimal("4.33") for item in subscriptions), Decimal("0"))
        answer = f"Tus suscripciones representan aproximadamente $ {monthly.quantize(Decimal('0.01'))} COP al mes."
    elif "cambi" in question or "resumen" in question:
        answer = f"Resumen del mes: ingresos $ {income} COP, gastos $ {expenses} COP y flujo neto $ {income - expenses} COP."
    else:
        answer = f"Este mes registras $ {expenses} COP en gastos y $ {income} COP en ingresos. Flujo neto: $ {income - expenses} COP."
    answer = _openai_answer(payload.question, income, expenses, by_category) or answer
    conversation = None
    if payload.conversation_id:
        conversation = db.scalar(select(AiConversation).where(AiConversation.id == payload.conversation_id, AiConversation.user_id == current_user.id))
        if conversation is None:
            raise HTTPException(status_code=404, detail="Conversación no encontrada")
    else:
        conversation = AiConversation(user_id=current_user.id, title=payload.question[:120])
        db.add(conversation); db.flush()
    db.add_all([
        AiMessage(conversation_id=conversation.id, user_id=current_user.id, role="user", content=payload.question),
        AiMessage(conversation_id=conversation.id, user_id=current_user.id, role="assistant", content=answer),
    ])
    db.commit()
    return AiResponse(answer=answer, data={"income": income, "expenses": expenses, "expense_by_category": by_category}, conversation_id=conversation.id)

@router.get("/insights")
def insights(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> dict:
    income, expenses, by_category = _metrics(db, current_user.id)
    unusual = []
    rows = db.scalars(select(Transaction).where(Transaction.user_id == current_user.id, Transaction.kind == "expense")).all()
    if rows:
        average = sum((row.amount for row in rows), Decimal("0")) / Decimal(len(rows))
        unusual = [{"description": row.description, "amount": row.amount, "occurred_at": row.occurred_at} for row in rows if row.amount > average * Decimal("2")]
    goals = []
    for goal in db.scalars(select(SavingsGoal).where(SavingsGoal.user_id == current_user.id)).all():
        remaining = max(Decimal("0"), goal.target_amount - goal.saved_amount)
        goals.append({"name": goal.name, "remaining": remaining, "periodic_contribution": goal.periodic_contribution, "estimated_periods": (remaining / goal.periodic_contribution).quantize(Decimal("1")) if goal.periodic_contribution else None})
    return {"income": income, "expenses": expenses, "net_flow": income - expenses, "expense_by_category": by_category, "unusual_expenses": unusual, "goal_projections": goals, "education": ["Compara el gasto por categoría antes de aumentar tu presupuesto.", "Mantén un fondo de emergencia y revisa las tasas de tus deudas."]}

@router.get("/conversations", response_model=list[AiConversationResponse])
def list_conversations(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    conversations = db.scalars(select(AiConversation).where(AiConversation.user_id == current_user.id).order_by(AiConversation.updated_at.desc())).all()
    result = []
    for conversation in conversations:
        messages = db.scalars(select(AiMessage).where(AiMessage.conversation_id == conversation.id).order_by(AiMessage.created_at)).all()
        result.append(AiConversationResponse.model_validate(conversation).model_copy(update={"messages": [AiMessageResponse.model_validate(message) for message in messages]}))
    return result

@router.get("/conversations/{conversation_id}", response_model=AiConversationResponse)
def get_conversation(conversation_id: str, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    conversation = db.scalar(select(AiConversation).where(AiConversation.id == conversation_id, AiConversation.user_id == current_user.id))
    if conversation is None:
        raise HTTPException(status_code=404, detail="Conversación no encontrada")
    messages = db.scalars(select(AiMessage).where(AiMessage.conversation_id == conversation.id).order_by(AiMessage.created_at)).all()
    return AiConversationResponse.model_validate(conversation).model_copy(update={"messages": [AiMessageResponse.model_validate(message) for message in messages]})
