from .models import AuditLog, User

def record_action(db, user: User | None, action: str, details: str | None = None) -> None:
    db.add(AuditLog(user_id=user.id if user else None, action=action, details=details))
