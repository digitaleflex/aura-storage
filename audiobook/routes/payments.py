from __future__ import annotations

from uuid import UUID

from fastapi import Depends, HTTPException, Query, Request
from starlette.concurrency import run_in_threadpool

from ..deps import get_admin, get_principal, request_id
from ..schemas import CheckoutIn, PromoCodeIn


def register_payment_routes(app):
    # ------------------------------------------------------------------
    # Public catalog and widget configuration (no server secret)
    # ------------------------------------------------------------------
    @app.get("/api/v1/plans")
    def public_plans(request: Request) -> dict:
        return request.app.state.service.list_plans()

    @app.get("/api/v1/payments/config")
    def payment_config(request: Request) -> dict:
        return request.app.state.service.payment_config()

    @app.post("/api/v1/subscriptions/checkout")
    def checkout(
        body: CheckoutIn,
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        if body.promo_code.strip():
            return request.app.state.service.apply_promo_code_to_checkout(
                listener_id=principal.listener_id,
                plan_code=body.plan_code,
                promo_code=body.promo_code,
                idempotency_key=body.idempotency_key,
                request_id=request_id(request),
            )
        return request.app.state.service.create_checkout(
            listener_id=principal.listener_id,
            plan_code=body.plan_code,
            idempotency_key=body.idempotency_key,
            request_id=request_id(request),
        )

    @app.get("/api/v1/subscriptions/me")
    def my_subscription(
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.subscription_summary(
            principal.listener_id
        )

    @app.post("/api/v1/subscriptions/{subscription_id}/cancel")
    def cancel_subscription(
        subscription_id: UUID,
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.cancel_subscription(
            listener_id=principal.listener_id,
            subscription_id=subscription_id,
        )

    @app.get("/api/v1/subscriptions/{subscription_id}")
    def get_subscription(
        subscription_id: UUID,
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_subscription(
            listener_id=principal.listener_id,
            subscription_id=subscription_id,
        )

    @app.get("/api/v1/downloads/quota")
    def download_quota(
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_quota_status(
            listener_id=principal.listener_id,
        )

    @app.get("/api/v1/payments/orders/{order_id}")
    def payment_order(
        order_id: UUID,
        request: Request,
        principal=Depends(get_principal),
    ) -> dict:
        return request.app.state.service.get_order(
            listener_id=principal.listener_id, order_id=order_id
        )

    # ------------------------------------------------------------------
    # KKiaPay webhook: authenticated by the shared header secret, never by
    # the payload. The transaction is verified server-side before any right.
    # ------------------------------------------------------------------
    @app.post("/api/v1/payments/kkiapay/webhook")
    async def kkiapay_webhook(request: Request) -> dict:
        raw_body = await request.body()
        signature = request.headers.get("x-kkiapay-secret", "")
        return await run_in_threadpool(
            request.app.state.service.handle_kkiapay_webhook,
            raw_body,
            signature,
        )

    # ------------------------------------------------------------------
    # Administration
    # ------------------------------------------------------------------
    @app.get("/api/v1/admin/payment-orders")
    def admin_payment_orders(
        request: Request,
        admin: dict = Depends(get_admin),
        limit: int = Query(default=100, ge=1, le=500),
    ) -> dict:
        del admin
        return request.app.state.service.list_admin_orders(limit=limit)

    # ------------------------------------------------------------------
    # Promo codes (admin)
    # ------------------------------------------------------------------
    @app.post("/api/v1/admin/promo-codes", status_code=201)
    def create_promo_code(
        body: PromoCodeIn,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        return request.app.state.service.create_promo_code(
            code=body.code,
            discount_type=body.discount_type,
            discount_value=body.discount_value,
            scope=body.scope,
            plan_code=body.plan_code,
            max_uses=body.max_uses,
            one_per_listener=body.one_per_listener,
        )

    @app.get("/api/v1/admin/promo-codes")
    def list_promo_codes(
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        return request.app.state.service.list_promo_codes()

    @app.post("/api/v1/admin/promo-codes/{promo_id}/deactivate")
    def deactivate_promo_code(
        promo_id: UUID,
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        result = request.app.state.service.deactivate_promo_code(promo_code_id=promo_id)
        if result is None:
            raise HTTPException(status_code=404, detail="promo code not found")
        return result

    @app.post("/api/v1/admin/subscriptions/expire")
    def admin_expire_subscriptions(
        request: Request,
        admin: dict = Depends(get_admin),
    ) -> dict:
        del admin
        return request.app.state.service.expire_subscriptions()
