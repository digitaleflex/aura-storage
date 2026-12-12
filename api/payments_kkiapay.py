"""KKiaPay payment provider for the portal (ported from ``audiobook/payments``).

A provider transaction is *evidence*, not a right: the subscription use case
still matches it to a server-side order (id, amount, currency) before granting
anything. Only the server-side verification endpoint is used. The browser
widget receives the public key and the amount frozen by the backend; private
and secret keys never leave the server.

Contract (KKiaPay server SDK):
  POST {base}/api/v1/transactions/status
  headers: X-SECRET-KEY, X-API-KEY, X-PRIVATE-KEY
  form:    transactionId
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen


class PaymentProviderError(RuntimeError):
    """The provider could not give a trustworthy answer."""

    def __init__(self, message: str, *, code: str = "PAYMENT_PROVIDER_ERROR") -> None:
        super().__init__(message)
        self.code = code


@dataclass(frozen=True)
class VerifiedTransaction:
    transaction_id: str
    status: str
    amount: int
    fees: int
    currency: str
    partner_id: str
    method: str = ""
    source: str = ""
    performed_at: str = ""
    failure_code: str = ""
    failure_message: str = ""

    @property
    def succeeded(self) -> bool:
        return self.status.strip().upper() == "SUCCESS"


class PaymentProviderPort(Protocol):
    name: str

    def verify_transaction(self, transaction_id: str) -> VerifiedTransaction:
        """Ask the provider for the authoritative state of a transaction."""
        ...

_SANDBOX_URL = "https://api-sandbox.kkiapay.me"
_LIVE_URL = "https://api.kkiapay.me"
_TRANSACTION_RE = re.compile(r"^[A-Za-z0-9_-]{1,200}$")


class HttpTransport(Protocol):
    def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        form: dict[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        """POST a form and return ``(status_code, body)`` without raising on 4xx/5xx."""
        ...


class UrllibHttpTransport:
    """Small stdlib transport: no extra runtime dependency for one endpoint."""

    def post(
        self,
        url: str,
        *,
        headers: dict[str, str],
        form: dict[str, str],
        timeout: float,
    ) -> tuple[int, bytes]:
        request = Request(
            url,
            data=urlencode(form).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urlopen(request, timeout=timeout) as response:
                return int(response.status), response.read()
        except HTTPError as exc:
            return int(exc.code), exc.read()
        except URLError as exc:
            raise PaymentProviderError(
                "payment provider unreachable", code="PAYMENT_PROVIDER_UNREACHABLE"
            ) from exc


class KKiaPayProvider:
    name = "kkiapay"

    def __init__(
        self,
        *,
        public_key: str,
        private_key: str,
        secret_key: str,
        sandbox: bool = True,
        base_url: str = "",
        timeout_seconds: float = 10.0,
        transport: HttpTransport | None = None,
    ) -> None:
        if not public_key or not private_key or not secret_key:
            raise ValueError("KKiaPay requires public, private and secret keys")
        self._public_key = public_key
        self._private_key = private_key
        self._secret_key = secret_key
        self._base_url = (
            base_url.rstrip("/") or (_SANDBOX_URL if sandbox else _LIVE_URL)
        )
        self._timeout = timeout_seconds
        self._transport = transport or UrllibHttpTransport()

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "X-SECRET-KEY": self._secret_key,
            "X-API-KEY": self._public_key,
            "X-PRIVATE-KEY": self._private_key,
        }

    def verify_transaction(self, transaction_id: str) -> VerifiedTransaction:
        if not isinstance(transaction_id, str) or not _TRANSACTION_RE.fullmatch(
            transaction_id
        ):
            raise PaymentProviderError(
                "invalid transaction reference", code="PAYMENT_TRANSACTION_INVALID"
            )

        status_code, body = self._transport.post(
            f"{self._base_url}/api/v1/transactions/status",
            headers=self._headers(),
            form={"transactionId": transaction_id},
            timeout=self._timeout,
        )
        if not 200 <= status_code < 300:
            raise PaymentProviderError(
                "payment provider rejected the verification",
                code="PAYMENT_PROVIDER_HTTP_ERROR",
            )
        payload = _json_object(body)
        _check_payload(payload, transaction_id)
        status = payload["status"]
        amount = payload["amount"]
        fees = payload.get("fees") or 0
        partner_id = payload.get("partnerId")
        # KKiaPay only processes XOF and does not echo a currency in the
        # verification payload; the order is always stored in XOF.
        return VerifiedTransaction(
            transaction_id=transaction_id,
            status=status,
            amount=amount,
            fees=fees,
            currency="XOF",
            partner_id=partner_id or "",
            method=str(payload.get("source") or ""),
            source=str(payload.get("source") or ""),
            performed_at=str(payload.get("performed_at") or ""),
            failure_code=str(payload.get("failureCode") or ""),
            failure_message=str(payload.get("failureMessage") or ""),
        )


def _json_object(body: bytes) -> dict:
    try:
        payload = json.loads(body)
    except (ValueError, UnicodeDecodeError) as exc:
        raise PaymentProviderError(
            "payment provider returned invalid JSON",
            code="PAYMENT_PROVIDER_INVALID_RESPONSE",
        ) from exc
    if not isinstance(payload, dict):
        raise PaymentProviderError(
            "payment provider returned an invalid payload",
            code="PAYMENT_PROVIDER_INVALID_RESPONSE",
        )
    return payload


def _check_payload(payload: dict, transaction_id: str) -> None:
    """Reject any answer that is not about this transaction or is malformed."""
    returned_id = payload.get("transactionId")
    if returned_id != transaction_id:
        raise PaymentProviderError(
            "payment provider returned another transaction",
            code="PAYMENT_PROVIDER_MISMATCH",
        )
    status = payload.get("status")
    if not isinstance(status, str) or not status.strip():
        raise PaymentProviderError(
            "payment provider returned no status",
            code="PAYMENT_PROVIDER_INVALID_RESPONSE",
        )
    _check_non_negative_int(payload.get("amount"), "amount")
    _check_non_negative_int(payload.get("fees") or 0, "fees")
    partner_id = payload.get("partnerId")
    if partner_id is not None and not isinstance(partner_id, str):
        raise PaymentProviderError(
            "payment provider returned an invalid partner id",
            code="PAYMENT_PROVIDER_INVALID_RESPONSE",
        )


def _check_non_negative_int(value, what: str) -> None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise PaymentProviderError(
            f"payment provider returned an invalid {what}",
            code="PAYMENT_PROVIDER_INVALID_RESPONSE",
        )
