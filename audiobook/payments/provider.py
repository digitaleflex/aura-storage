"""Payment provider boundary.

The audiobook domain depends on this small port, never on a provider SDK or on
provider-specific JSON. A provider transaction is *evidence*, not a right: the
subscription service must still match it to a server-side order before granting
anything.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol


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
