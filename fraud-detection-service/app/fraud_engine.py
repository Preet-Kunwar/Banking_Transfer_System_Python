import logging
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Callable, Dict, Optional

import httpx
import redis

from .config import settings

logger = logging.getLogger("fraud-detection-service.engine")

VERIFICATION_REQUIRED_TOPIC = "verification.required"
FRAUD_CHECK_CLEAN_TOPIC = "fraud.check.clean"


@dataclass
class FraudCheckResult:
    fraud: bool
    reason: Optional[str] = None


def get_sender_balance(account_number: str) -> Decimal:
    resp = httpx.get(
        f"{settings.account_service_url}/api/v1/accounts/{account_number}/balance",
        headers={
            "X-Internal-Secret": settings.internal_gateway_secret,
            "X-Service-Name": "fraud-detection-service",
        },
        timeout=10.0,
    )
    resp.raise_for_status()
    return Decimal(str(resp.json()))


def is_velocity_exceeded(redis_client: redis.Redis, account_number: str) -> bool:
    key = f"fraud:velocity{account_number}"
    count = redis_client.incr(key)
    if count == 1:
        redis_client.expire(key, 60)
    logger.info(
        "Velocity check - account: %s count: %s/%s",
        account_number,
        count,
        settings.fraud_max_transactions_per_minute,
    )
    return count > settings.fraud_max_transactions_per_minute


def is_amount_suspicious(redis_client: redis.Redis, account_number: str, amount: Decimal) -> bool:
    avg_key = f"fraud:avg_amount{account_number}"
    avg_str = redis_client.get(avg_key)
    if avg_str is None:
        redis_client.set(avg_key, str(amount))
        return False

    avg_amount = Decimal(avg_str)
    threshold = avg_amount * Decimal(str(settings.fraud_suspicious_amount_multiplier))
    new_avg = ((avg_amount + amount) / Decimal("2")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    redis_client.set(avg_key, str(new_avg))

    absolute_minimum = Decimal("3000")
    suspicious = amount > absolute_minimum and amount > threshold
    logger.info(
        "Amount check - amount: %s threshold: %s absoluteMinimum: %s suspicious: %s",
        amount,
        threshold,
        absolute_minimum,
        suspicious,
    )
    return suspicious


def is_balance_check_failed(sender_balance: Decimal, amount: Decimal) -> bool:
    max_allowed = sender_balance * Decimal(str(settings.fraud_max_balance_percentage))
    failed = amount > max_allowed
    logger.info("Balance check - amount: %s maxAllowed: %s suspicious: %s", amount, max_allowed, failed)
    return failed


def perform_fraud_checks(
    redis_client: redis.Redis,
    account_number: str,
    amount: Decimal,
    sender_balance: Decimal,
) -> FraudCheckResult:
    if is_velocity_exceeded(redis_client, account_number):
        return FraudCheckResult(True, "Too many transactions in 60 seconds - Velocity limit exceeded")
    if is_amount_suspicious(redis_client, account_number, amount):
        return FraudCheckResult(True, "Unusual transaction amount - exceeds 3x your average")
    if sender_balance > Decimal("0") and is_balance_check_failed(sender_balance, amount):
        return FraudCheckResult(True, "Transaction exceed 90% of account balance")
    return FraudCheckResult(False, None)


def check_transaction(
    payload: Dict[str, Any],
    redis_client: redis.Redis,
    publish_fn: Callable[[str, str, Dict[str, Any]], None],
    balance_fetcher: Callable[[str], Decimal] = get_sender_balance,
) -> FraudCheckResult:
    tx_id = str(payload.get("transactionId"))
    account_number = str(payload.get("senderAccountNumber"))
    amount = Decimal(str(payload.get("amount")))

    sender_balance = balance_fetcher(account_number)
    logger.info("Checking transaction: %s account: %s amount: %s balance: %s", tx_id, account_number, amount, sender_balance)

    result = perform_fraud_checks(redis_client, account_number, amount, sender_balance)
    if result.fraud:
        logger.info("Suspicious activity detected - account: %s reason: %s - requesting OTP", account_number, result.reason)
        publish_fn(
            VERIFICATION_REQUIRED_TOPIC,
            tx_id,
            {
                "transactionId": tx_id,
                "accountNumber": account_number,
                "amount": str(amount),
                "reason": result.reason,
            },
        )
    else:
        logger.info("Transaction clean: %s", tx_id)
        publish_fn(
            FRAUD_CHECK_CLEAN_TOPIC,
            tx_id,
            {
                "transactionId": tx_id,
                "isFraud": False,
                "reason": None,
            },
        )
    return result
