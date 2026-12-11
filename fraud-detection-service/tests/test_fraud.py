from decimal import Decimal

from app.fraud_engine import check_transaction


class FakeRedis:
    def __init__(self):
        self.store = {}

    def incr(self, key):
        val = int(self.store.get(key, "0")) + 1
        self.store[key] = str(val)
        return val

    def expire(self, key, seconds):
        return True

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value):
        self.store[key] = str(value)


def test_clean_and_fraud_rules():
    r = FakeRedis()
    published = []

    def pub(topic, key, payload):
        published.append((topic, key, payload))

    # Clean transaction
    res1 = check_transaction(
        {"transactionId": "tx1", "senderAccountNumber": "111", "amount": "500.00"},
        r,
        pub,
        balance_fetcher=lambda _: Decimal("5000.00"),
    )
    assert res1.fraud is False
    assert published[-1][0] == "fraud.check.clean"

    # >90% balance triggers verification.required
    res2 = check_transaction(
        {"transactionId": "tx2", "senderAccountNumber": "111", "amount": "950.00"},
        r,
        pub,
        balance_fetcher=lambda _: Decimal("1000.00"),
    )
    assert res2.fraud is True
    assert published[-1][0] == "verification.required"
    assert "90%" in published[-1][2]["reason"]
