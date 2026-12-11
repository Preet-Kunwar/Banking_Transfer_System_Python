from app.notifier import handle_kafka_event


def test_login_and_transaction_otp_notifications():
    sent = []

    def fake_send(to, subject, body):
        sent.append((to, subject, body))

    handle_kafka_event(
        "auth.login.otp",
        {"username": "aarav", "fullName": "Aarav", "email": "aarav@example.com", "otp": "123456", "expiryMinutes": 5},
        email_sender=fake_send,
    )
    assert len(sent) == 1
    assert sent[0][0] == "aarav@example.com"
    assert "123456" in sent[0][2]

    handle_kafka_event(
        "transaction.otp.generated",
        {"accountNumber": "111", "otp": "654321", "transactionId": "tx-1", "amount": "5000", "reason": "90% limit"},
        email_sender=fake_send,
        email_resolver=lambda acct: "user@example.com",
    )
    assert len(sent) == 2
    assert sent[1][0] == "user@example.com"
    assert "654321" in sent[1][2]
