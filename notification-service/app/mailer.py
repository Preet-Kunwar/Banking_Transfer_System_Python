import logging
import smtplib
from email.message import EmailMessage

from .config import settings

logger = logging.getLogger("notification-service.mailer")


def send_email(to: str, subject: str, body: str) -> None:
    if not settings.spring_mail_password:
        logger.warning("SMTP password not configured; skipping email to %s | Subject: %s", to, subject)
        return

    msg = EmailMessage()
    msg["From"] = settings.spring_mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)

    try:
        with smtplib.SMTP(settings.spring_mail_host, settings.spring_mail_port, timeout=15) as server:
            server.ehlo()
            server.starttls()
            server.ehlo()
            if settings.spring_mail_username:
                server.login(settings.spring_mail_username, settings.spring_mail_password)
            server.send_message(msg)
        logger.info("Email sent successfully to %s | Subject: %s", to, subject)
    except Exception as exc:
        logger.warning("SMTP email delivery failed for recipient %s: %s", to, exc)
