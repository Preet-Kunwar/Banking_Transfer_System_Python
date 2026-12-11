import json
import logging
import secrets
import threading
from typing import Any, Dict, Optional

from kafka import KafkaConsumer, KafkaProducer

from .config import settings
from .database import SessionLocal
from .models import Transaction, TransactionStatus
from .redis_client import get_redis
from .services.transaction_service import process_clean_result

logger = logging.getLogger("transaction-service.kafka")

OTP_EXPIRY_MINUTES = 5
TRANSACTION_OTP_GENERATED_TOPIC = "transaction.otp.generated"

_producer: Optional[KafkaProducer] = None
_producer_lock = threading.Lock()


def get_producer() -> KafkaProducer:
    global _producer
    if _producer is None:
        with _producer_lock:
            if _producer is None:
                _producer = KafkaProducer(
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    value_serializer=lambda v: json.dumps(v, default=str).encode("utf-8"),
                    key_serializer=lambda k: k.encode("utf-8") if k else None,
                )
    return _producer


def publish_event(topic: str, key: str, payload: Dict[str, Any]) -> None:
    try:
        producer = get_producer()
        producer.send(topic, key=key, value=payload)
        producer.flush(timeout=5)
    except Exception as exc:
        logger.error("Failed to publish Kafka event to %s: %s", topic, exc)


def start_consumer(stop_event: threading.Event) -> threading.Thread:
    def _run():
        while not stop_event.is_set():
            consumer = None
            try:
                consumer = KafkaConsumer(
                    "verification.required",
                    "fraud.check.clean",
                    bootstrap_servers=settings.spring_kafka_bootstrap_servers.split(","),
                    group_id="transaction-service-group",
                    auto_offset_reset="earliest",
                    enable_auto_commit=True,
                    value_deserializer=lambda m: json.loads(m.decode("utf-8")),
                    consumer_timeout_ms=1000,
                )
                logger.info("Kafka consumer subscribed to verification.required, fraud.check.clean")
                while not stop_event.is_set():
                    for msg in consumer:
                        if stop_event.is_set():
                            break
                        _handle_message(msg.topic, msg.value)
            except Exception as exc:
                if not stop_event.is_set():
                    logger.warning("Transaction Kafka consumer reconnecting after error: %s", exc)
                    stop_event.wait(3)
            finally:
                if consumer is not None:
                    try:
                        consumer.close()
                    except Exception:
                        pass

    thread = threading.Thread(target=_run, name="transaction-kafka-consumer", daemon=True)
    thread.start()
    return thread


def _handle_message(topic: str, payload: Dict[str, Any]) -> None:
    db = SessionLocal()
    try:
        if topic == "verification.required":
            tx_id = payload.get("transactionId")
            account_number = payload.get("accountNumber")
            reason = payload.get("reason")
            logger.info("Verification required - transaction: %s reason: %s", tx_id, reason)

            tx = db.query(Transaction).filter(Transaction.id == tx_id).first()
            if not tx:
                logger.error("Transaction not found: %s", tx_id)
                return
            if tx.status != TransactionStatus.PROCESSING:
                logger.warning("Transaction %s not PROCESSING - skipping", tx_id)
                return

            otp = f"{secrets.randbelow(1_000_000):06d}"
            otp_key = f"verification:otp{tx_id}"
            get_redis().setex(otp_key, OTP_EXPIRY_MINUTES * 60, otp)

            tx.status = TransactionStatus.PENDING_VERIFICATION
            tx.failure_reason = reason
            db.commit()

            logger.info(
                "TRANSACTION OTP GENERATED | txId=%s | account=%s | otp=%s | expiresIn=%sm",
                tx_id,
                account_number,
                otp,
                OTP_EXPIRY_MINUTES,
            )

            publish_event(
                TRANSACTION_OTP_GENERATED_TOPIC,
                tx_id,
                {
                    "transactionId": tx_id,
                    "accountNumber": account_number,
                    "reason": reason,
                    "otp": otp,
                    "amount": payload.get("amount"),
                },
            )
        elif topic == "fraud.check.clean":
            tx_id = payload.get("transactionId")
            logger.info("Fraud check clean event received for transaction: %s", tx_id)
            process_clean_result(db, tx_id)
    except Exception as exc:
        logger.error("Error handling Kafka topic %s: %s", topic, exc)
    finally:
        db.close()
