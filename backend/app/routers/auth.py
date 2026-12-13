from datetime import datetime, timedelta, timezone
import secrets
import jwt
import json
from urllib import parse as urllib_parse
from urllib import request as urllib_request
from uuid import UUID
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..db import get_db
from ..audit import record_action
from ..email_service import send_action_email
from ..models import User, UserActionToken, UserSession
from ..schemas import (ActionTokenResponse, EmailRequest, LoginRequest,
                       GoogleLoginRequest,
                       PasswordResetRequest, RefreshRequest, RegisterRequest,
                       SessionResponse, TokenResponse, UserResponse, VerifyTokenRequest)
from ..security import (create_access_token, create_refresh_token, get_settings,
                        get_current_user, hash_password, password_hash, verify_password, verify_totp)

router = APIRouter(prefix="/auth", tags=["auth"])

def _action_token(user: User, purpose: str, db: Session) -> str:
    raw = secrets.token_urlsafe(32)
    token = UserActionToken(user_id=user.id, purpose=purpose, token_hash=password_hash.hash(raw), expires_at=datetime.now(timezone.utc) + timedelta(hours=1))
    db.add(token); db.commit()
    return raw

def _tokens(user: User, db: Session) -> TokenResponse:
    session = UserSession(user_id=user.id, expires_at=datetime.now(timezone.utc) + timedelta(days=get_settings().refresh_token_expire_days), token_hash="pending")
    db.add(session); db.flush()
    refresh_token = create_refresh_token(session.id)
    session.token_hash = password_hash.hash(refresh_token)
    db.commit(); db.refresh(user)
    return TokenResponse(access_token=create_access_token(user.id), refresh_token=refresh_token, user=user)

@router.post("/register", response_model=TokenResponse, status_code=status.HTTP_201_CREATED)
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> TokenResponse:
    if db.scalar(select(User).where(User.email == payload.email.lower())):
        raise HTTPException(status_code=409, detail="El correo ya está registrado")
    user = User(email=payload.email.lower(), full_name=payload.full_name.strip(), password_hash=hash_password(payload.password))
    db.add(user); db.flush()
    record_action(db, user, "auth.register")
    return _tokens(user, db)

@router.post("/login", response_model=TokenResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Correo o contraseña incorrectos")
    if user.two_factor_enabled and (payload.otp_code is None or user.two_factor_secret is None or not verify_totp(user.two_factor_secret, payload.otp_code)):
        raise HTTPException(status_code=401, detail="Código 2FA requerido o inválido")
    record_action(db, user, "auth.login")
    return _tokens(user, db)

@router.post("/google", response_model=TokenResponse)
def google_login(payload: GoogleLoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    settings = get_settings()
    if not settings.google_client_id:
        raise HTTPException(status_code=503, detail="El inicio de sesión con Google no está configurado")
    query = urllib_parse.urlencode({"id_token": payload.id_token})
    try:
        with urllib_request.urlopen(f"https://oauth2.googleapis.com/tokeninfo?{query}", timeout=8) as response:
            claims = json.loads(response.read().decode("utf-8"))
    except (OSError, ValueError):
        raise HTTPException(status_code=401, detail="Token de Google inválido")
    if claims.get("aud") != settings.google_client_id or not claims.get("sub") or not claims.get("email") or claims.get("email_verified") not in {"true", True}:
        raise HTTPException(status_code=401, detail="Token de Google no verificable")
    email = claims["email"].lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, full_name=claims.get("name") or email.split("@", 1)[0], password_hash=hash_password(secrets.token_urlsafe(32)), email_verified=True, google_subject=claims["sub"], profile_photo_url=claims.get("picture"))
        db.add(user); db.flush()
    elif user.google_subject not in (None, claims["sub"]):
        raise HTTPException(status_code=409, detail="La cuenta de Google no coincide con el usuario")
    else:
        user.google_subject = claims["sub"]
        user.email_verified = True
        if claims.get("picture"):
            user.profile_photo_url = claims["picture"]
    return _tokens(user, db)

@router.post("/refresh", response_model=TokenResponse)
def refresh(payload: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    try:
        decoded = jwt.decode(payload.refresh_token, get_settings().secret_key, algorithms=["HS256"])
        if decoded.get("type") != "refresh":
            raise ValueError
        session_id = UUID(decoded["sid"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        raise HTTPException(status_code=401, detail="Refresh token inválido")
    session = db.get(UserSession, session_id)
    expires_at = session.expires_at.replace(tzinfo=timezone.utc) if session is not None and session.expires_at.tzinfo is None else (session.expires_at if session is not None else None)
    if session is None or session.revoked_at is not None or expires_at <= datetime.now(timezone.utc) or not password_hash.verify(payload.refresh_token, session.token_hash):
        raise HTTPException(status_code=401, detail="Refresh token revocado o expirado")
    session.revoked_at = datetime.now(timezone.utc)
    user = db.get(User, session.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="Usuario no disponible")
    return _tokens(user, db)

@router.get("/sessions", response_model=list[SessionResponse])
def list_sessions(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    return list(db.scalars(select(UserSession).where(UserSession.user_id == current_user.id).order_by(UserSession.created_at.desc())))

@router.post("/logout-all", status_code=204)
def logout_all(db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    db.execute(update(UserSession).where(UserSession.user_id == current_user.id, UserSession.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    db.commit()

@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: UUID, db: Session = Depends(get_db), current_user: User = Depends(get_current_user)):
    session = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == current_user.id))
    if session is None:
        raise HTTPException(status_code=404, detail="Sesión no encontrada")
    session.revoked_at = datetime.now(timezone.utc)
    db.commit()

@router.post("/verify-email/request", response_model=ActionTokenResponse)
def request_email_verification(payload: EmailRequest, db: Session = Depends(get_db)) -> ActionTokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    raw_token = _action_token(user, "email_verify", db) if user is not None and not user.email_verified else None
    if raw_token and get_settings().environment != "development":
        send_action_email(user.email, "email_verify", raw_token)
    development_token = raw_token
    return ActionTokenResponse(accepted=True, development_token=development_token if get_settings().environment == "development" else None)

@router.post("/verify-email", response_model=UserResponse)
def verify_email(payload: VerifyTokenRequest, db: Session = Depends(get_db)) -> User:
    tokens = db.scalars(select(UserActionToken).where(UserActionToken.purpose == "email_verify", UserActionToken.consumed_at.is_(None))).all()
    token = next((item for item in tokens if password_hash.verify(payload.token, item.token_hash)), None)
    if token is None or (token.expires_at.replace(tzinfo=timezone.utc) if token.expires_at.tzinfo is None else token.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Token de verificación inválido o expirado")
    user = db.get(User, token.user_id)
    token.consumed_at = datetime.now(timezone.utc)
    user.email_verified = True
    db.commit(); db.refresh(user)
    return user

@router.post("/password-reset/request", response_model=ActionTokenResponse)
def request_password_reset(payload: EmailRequest, db: Session = Depends(get_db)) -> ActionTokenResponse:
    user = db.scalar(select(User).where(User.email == payload.email.lower()))
    raw_token = _action_token(user, "password_reset", db) if user is not None else None
    if raw_token and get_settings().environment != "development":
        send_action_email(user.email, "password_reset", raw_token)
    development_token = raw_token
    return ActionTokenResponse(accepted=True, development_token=development_token if get_settings().environment == "development" else None)

@router.post("/password-reset", response_model=ActionTokenResponse)
def password_reset(payload: PasswordResetRequest, db: Session = Depends(get_db)) -> ActionTokenResponse:
    tokens = db.scalars(select(UserActionToken).where(UserActionToken.purpose == "password_reset", UserActionToken.consumed_at.is_(None))).all()
    token = next((item for item in tokens if password_hash.verify(payload.token, item.token_hash)), None)
    if token is None or (token.expires_at.replace(tzinfo=timezone.utc) if token.expires_at.tzinfo is None else token.expires_at) <= datetime.now(timezone.utc):
        raise HTTPException(status_code=400, detail="Token de recuperación inválido o expirado")
    user = db.get(User, token.user_id)
    user.password_hash = hash_password(payload.new_password)
    token.consumed_at = datetime.now(timezone.utc)
    db.execute(update(UserSession).where(UserSession.user_id == user.id, UserSession.revoked_at.is_(None)).values(revoked_at=datetime.now(timezone.utc)))
    db.commit()
    return ActionTokenResponse(accepted=True)

