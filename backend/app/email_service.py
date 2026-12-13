from email.message import EmailMessage
import smtplib

from .config import get_settings

def send_action_email(recipient: str, purpose: str, token: str) -> bool:
    """Send an action link when SMTP is configured; never log the token."""
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_user or not settings.smtp_password:
        return False
    subject = "Verifica tu correo en FinTrack" if purpose == "email_verify" else "Restablece tu contraseña de FinTrack"
    message = EmailMessage()
    message["From"] = settings.email_from
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(f"Tu código temporal de FinTrack es: {token}\nExpira en una hora.")
    try:
        with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=10) as smtp:
            smtp.starttls()
            smtp.login(settings.smtp_user, settings.smtp_password)
            smtp.send_message(message)
        return True
    except OSError:
        return False
