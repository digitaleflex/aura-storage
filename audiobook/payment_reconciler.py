"""Payment reconciliation worker (Lot 3).

Periodically expires stale pending orders and lists still-pending ones for
manual/automated reconciliation against the provider. Run as a separate
process::

    python -m audiobook.payment_reconciler
"""
from __future__ import annotations

import time

from .config import Settings
from .db import Database
from .repository import Repository


def reconcile_once(repo: Repository, payment_provider) -> int:
    expired = repo.expire_pending_payment_orders()
    done = expired
    if payment_provider is None:
        return done
    for order in repo.list_pending_payment_orders(limit=50):
        tx_id = order.get("provider_transaction_id")
        if not tx_id:
            continue
        try:
            verified = payment_provider.verify_transaction(str(tx_id))
        except Exception:
            continue
        if verified.succeeded and verified.partner_id == str(order["id"]) and verified.amount == int(order["amount_xof"]):
            try:
                repo.apply_successful_payment(
                    order["id"],
                    transaction_id=str(tx_id),
                    payment_method=verified.method,
                    fees_xof=verified.fees,
                )
                done += 1
            except Exception:
                pass
        elif not verified.succeeded:
            try:
                repo.mark_order_failed(order["id"], failure_code=verified.failure_code, failure_message=verified.failure_message)
                done += 1
            except Exception:
                pass
    return done


def main() -> None:
    settings = Settings.from_env()
    db = Database(settings.dsn, settings.schema)
    repo = Repository(db, settings)
    provider = None
    if settings.kkiapay_configured:
        from .payments import KKiaPayProvider

        provider = KKiaPayProvider(
            public_key=settings.kkiapay_public_key,
            private_key=settings.kkiapay_private_key,
            secret_key=settings.kkiapay_secret_key,
            sandbox=settings.kkiapay_sandbox,
            base_url=settings.kkiapay_base_url,
            timeout_seconds=settings.kkiapay_timeout_seconds,
        )
    while True:
        reconcile_once(repo, provider)
        time.sleep(60)


if __name__ == "__main__":
    main()