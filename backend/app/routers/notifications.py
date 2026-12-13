from datetime import datetime, timezone
from uuid import UUID
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..db import get_db
from ..fcm import send_push
from ..models import DeviceToken, Notification, User
from ..schemas import (DeviceTokenCreate, DeviceTokenResponse,
                       NotificationCreate, NotificationResponse)
from ..security import get_current_user

router = APIRouter(prefix="/notifications", tags=["notifications"])

@router.post("/devices", response_model=DeviceTokenResponse, status_code=201)
def register_device(payload: DeviceTokenCreate, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> DeviceToken:
    device = db.scalar(select(DeviceToken).where(DeviceToken.token == payload.token))
    if device is not None and device.user_id != current_user.id:
        raise HTTPException(status_code=409, detail="El token ya está asociado a otro usuario")
    if device is None:
        device = DeviceToken(user_id=current_user.id, **payload.model_dump())
        db.add(device)
    else:
        device.platform = payload.platform; device.active = True
    db.commit(); db.refresh(device)
    return device

@router.delete("/devices/{device_id}", status_code=204)
def unregister_device(device_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> None:
    device = db.scalar(select(DeviceToken).where(DeviceToken.id == device_id, DeviceToken.user_id == current_user.id))
    if device is None:
        raise HTTPException(status_code=404, detail="Dispositivo no encontrado")
    device.active = False
    db.commit()

@router.post("", response_model=NotificationResponse, status_code=201)
def create_notification(payload: NotificationCreate, background_tasks: BackgroundTasks, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Notification:
    notification = Notification(user_id=current_user.id, **payload.model_dump())
    db.add(notification); db.commit(); db.refresh(notification)
    tokens = db.scalars(select(DeviceToken.token).where(DeviceToken.user_id == current_user.id, DeviceToken.active.is_(True))).all()
    background_tasks.add_task(send_push, tokens, notification.title, notification.body)
    return notification

@router.get("", response_model=list[NotificationResponse])
def list_notifications(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> list[Notification]:
    return list(db.scalars(select(Notification).where(Notification.user_id == current_user.id).order_by(Notification.created_at.desc())))

@router.post("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(notification_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)) -> Notification:
    notification = db.scalar(select(Notification).where(Notification.id == notification_id, Notification.user_id == current_user.id))
    if notification is None:
        raise HTTPException(status_code=404, detail="Notificación no encontrada")
    notification.read_at = datetime.now(timezone.utc)
    db.commit(); db.refresh(notification)
    return notification
