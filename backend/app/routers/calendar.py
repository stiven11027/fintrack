from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..models import Debt, Reminder, Subscription, User
from ..schemas import (CalendarEvent, ReminderCreate, ReminderResponse,
                       SubscriptionCreate, SubscriptionResponse)
from ..security import get_current_user

router = APIRouter(tags=["calendar"])

@router.post("/subscriptions", response_model=SubscriptionResponse, status_code=201)
def create_subscription(payload: SubscriptionCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Subscription:
    subscription = Subscription(user_id=current_user.id, **payload.model_dump())
    db.add(subscription); db.commit(); db.refresh(subscription)
    return subscription

@router.get("/subscriptions", response_model=list[SubscriptionResponse])
def list_subscriptions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[Subscription]:
    return list(db.scalars(select(Subscription).where(Subscription.user_id == current_user.id, Subscription.active.is_(True)).order_by(Subscription.next_renewal)))

@router.post("/reminders", response_model=ReminderResponse, status_code=201)
def create_reminder(payload: ReminderCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Reminder:
    reminder = Reminder(user_id=current_user.id, **payload.model_dump())
    db.add(reminder); db.commit(); db.refresh(reminder)
    return reminder

@router.get("/reminders", response_model=list[ReminderResponse])
def list_reminders(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[Reminder]:
    return list(db.scalars(select(Reminder).where(Reminder.user_id == current_user.id, Reminder.completed.is_(False)).order_by(Reminder.due_at)))

@router.get("/calendar", response_model=list[CalendarEvent])
def calendar(start: datetime | None = None, end: datetime | None = None, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[CalendarEvent]:
    window_start = start or datetime.now(timezone.utc)
    window_end = end or window_start + timedelta(days=90)
    events: list[CalendarEvent] = []
    for subscription in db.scalars(select(Subscription).where(Subscription.user_id == current_user.id, Subscription.active.is_(True), Subscription.next_renewal >= window_start, Subscription.next_renewal <= window_end)).all():
        events.append(CalendarEvent(title=subscription.name, due_at=subscription.next_renewal, kind="subscription", amount=subscription.amount, source_id=subscription.id))
    for reminder in db.scalars(select(Reminder).where(Reminder.user_id == current_user.id, Reminder.completed.is_(False), Reminder.due_at >= window_start, Reminder.due_at <= window_end)).all():
        events.append(CalendarEvent(title=reminder.title, due_at=reminder.due_at, kind=reminder.kind, source_id=reminder.id))
    for debt in db.scalars(select(Debt).where(Debt.user_id == current_user.id, Debt.status == "active", Debt.due_date.is_not(None), Debt.due_date >= window_start, Debt.due_date <= window_end)).all():
        events.append(CalendarEvent(title=f"Pago a {debt.creditor}", due_at=debt.due_date, kind="debt", amount=debt.monthly_payment, source_id=debt.id))
    return sorted(events, key=lambda event: event.due_at)
