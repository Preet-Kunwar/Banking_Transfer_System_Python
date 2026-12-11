from decimal import Decimal
from typing import Any, Dict

import httpx

from ..config import settings
from ..exceptions import ApiException


def _headers() -> Dict[str, str]:
    return {
        "X-Internal-Secret": settings.internal_gateway_secret,
        "X-Service-Name": "transaction-service",
    }


def _raise_from_response(resp: httpx.Response) -> None:
    message = "Service communication error"
    try:
        data = resp.json()
        if isinstance(data, dict) and data.get("message"):
            message = str(data["message"])
    except Exception:
        pass
    raise ApiException(resp.status_code, message)


def get_account_internal(account_number: str) -> Dict[str, Any]:
    resp = httpx.get(
        f"{settings.account_service_url}/api/v1/accounts/internal/{account_number}",
        headers=_headers(),
        timeout=10.0,
    )
    if resp.status_code == 404:
        raise ApiException(404, "Receiver account does not exist.")
    if resp.status_code >= 400:
        _raise_from_response(resp)
    return resp.json()


def deduct_balance(account_number: str, amount: Decimal) -> None:
    resp = httpx.put(
        f"{settings.account_service_url}/api/v1/accounts/{account_number}/deduct",
        params={"amount": str(amount)},
        headers=_headers(),
        timeout=10.0,
    )
    if resp.status_code >= 400:
        _raise_from_response(resp)


def credit_balance(account_number: str, amount: Decimal) -> None:
    resp = httpx.put(
        f"{settings.account_service_url}/api/v1/accounts/{account_number}/credit",
        params={"amount": str(amount)},
        headers=_headers(),
        timeout=10.0,
    )
    if resp.status_code >= 400:
        _raise_from_response(resp)


def activate_account(account_number: str) -> None:
    resp = httpx.put(
        f"{settings.account_service_url}/api/v1/accounts/{account_number}/activate",
        headers=_headers(),
        timeout=10.0,
    )
    if resp.status_code >= 400:
        _raise_from_response(resp)
