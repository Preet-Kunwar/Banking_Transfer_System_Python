import logging
from typing import Any, Callable, Dict, Optional

import httpx

from .config import settings
from .mailer import send_email

logger = logging.getLogger("notification-service.notifier")


def resolve_account_email(account_number: str) -> Optional[str]:
    try:
        resp = httpx.get(
            f"{settings.account_service_url}/api/v1/accounts/internal/{account_number}/contact",
            headers={
                "X-Internal-Secret": settings.internal_gateway_secret,
                "X-Service-Name": "notification-service",
            },
            timeout=10.0,
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("email")
    except Exception as exc:
        logger.warning("Failed to fetch contact email for account %s: %s", account_number, exc)
        return None


def send_alert(
    account_number: Optional[str],
    subject: str,
    message: str,
    email_sender: Callable[[str, str, str], None] = send_email,
    email_resolver: Callable[[str], Optional[str]] = resolve_account_email,
) -> None:
    if not account_number or not str(account_number).strip() or account_number == "BANK_OPENING":
        return

    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
    logger.info("NOTIFICATION DISPATCH | Account: %s | Subject: %s", account_number, subject)
    logger.info("Notification Message: %s", message)
    logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

    recipient_email = email_resolver(account_number)
    if not recipient_email:
        logger.warn("Could not resolve email for account %s; skipping SMTP send.", account_number) if hasattr(logger, "warn") else logger.warning("Could not resolve email for account %s; skipping SMTP send.", account_number)
        return

    email_sender(recipient_email, subject, message)


def handle_kafka_event(
    topic: str,
    payload: Dict[str, Any],
    email_sender: Callable[[str, str, str], None] = send_email,
    email_resolver: Callable[[str], Optional[str]] = resolve_account_email,
) -> None:
    if topic == "auth.login.otp":
        username = payload.get("username", "unknown")
        email = payload.get("email")
        full_name = payload.get("fullName", "Customer")
        otp = payload.get("otp")
        expiry_minutes = payload.get("expiryMinutes", 5)

        if not email or not otp:
            logger.warning("Received incomplete login OTP event for username=%s", username)
            return

        logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")
        logger.info(
            "LOGIN OTP NOTIFICATION | username=%s | email=%s | otp=%s | validFor=%sm",
            username,
            email,
            otp,
            expiry_minutes,
        )
        logger.info("━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━")

        subject = "Your Login Verification OTP"
        body = (
            f"Hello {full_name},\n\n"
            f"Your one-time verification code to sign in is: {otp}\n"
            f"This code is valid for {expiry_minutes} minutes.\n\n"
            f"If you did not attempt to sign in, please ignore this email."
        )
        email_sender(email, subject, body)

    elif topic == "transaction.completed":
        sender_acct = payload.get("senderAccountNumber")
        receiver_acct = payload.get("receiverAccountNumber")
        amount = payload.get("amount")

        send_alert(
            sender_acct,
            "DEBIT ALERT",
            f"₹{amount} debited from account {sender_acct}",
            email_sender=email_sender,
            email_resolver=email_resolver,
        )
        send_alert(
            receiver_acct,
            "CREDIT ALERT",
            f"₹{amount} credited to account {receiver_acct}",
            email_sender=email_sender,
            email_resolver=email_resolver,
        )

    elif topic == "fraud.detected":
        acct = payload.get("accountNumber")
        reason = payload.get("reason")
        send_alert(
            acct,
            "SECURITY ALERT: ACCOUNT BLOCKED",
            f"Your account {acct} has been blocked. Reason: {reason}. Please contact your bank immediately.",
            email_sender=email_sender,
            email_resolver=email_resolver,
        )

    elif topic == "transaction.otp.generated":
        acct = payload.get("accountNumber")
        otp = payload.get("otp")
        tx_id = payload.get("transactionId")
        amount = payload.get("amount")
        reason = payload.get("reason")

        logger.info(
            "TRANSACTION OTP NOTIFICATION | txId=%s | account=%s | amount=%s | otp=%s | reason=%s",
            tx_id,
            acct,
            amount,
            otp,
            reason,
        )

        send_alert(
            acct,
            "TRANSACTION VERIFICATION REQUIRED",
            (
                f"Suspicious activity detected on your account. Reason: {reason}. "
                f"A transaction of ₹{amount} (Ref: {tx_id}) is pending verification. "
                f"Your OTP is: {otp}. Valid for 5 minutes. "
                f"If this wasn't you, ignore this message and the transaction will be cancelled and refunded."
            ),
            email_sender=email_sender,
            email_resolver=email_resolver,
        )

    elif topic == "transaction.refunded":
        sender_acct = payload.get("senderAccountNumber")
        amount = payload.get("amount")
        reason = payload.get("reason")
        send_alert(
            sender_acct,
            "REFUND PROCESSED",
            f"Your transaction of ₹{amount} was cancelled. Reason: {reason}. ₹{amount} has been refunded to account {sender_acct}.",
            email_sender=email_sender,
            email_resolver=email_resolver,
        )
