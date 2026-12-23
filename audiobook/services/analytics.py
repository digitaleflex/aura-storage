"""Service: Analytics."""
from __future__ import annotations

from datetime import datetime

from .. import auth
from ..ids import utcnow
from .base import BaseService


class AnalyticsService(BaseService):
    # ------------------------------------------------------------------
    # History, stats, dashboard, contracts (Lot 2)
    # ------------------------------------------------------------------
    def listening_history(
        self, principal: auth.Principal, *, limit: int = 50
    ) -> list[dict]:
        return self.repo.listening_history(principal.listener_id, limit=limit)

    def listening_stats(self, principal: auth.Principal) -> dict:
        return self.repo.listening_stats(principal.listener_id)

    def yearly_recap(
        self, principal: auth.Principal, *, year: int | None = None
    ) -> dict:
        return self.repo.yearly_recap(
            principal.listener_id, year or utcnow().year
        )

    def access_refusal_dashboard(self, *, limit: int = 200) -> dict:
        return self.repo.access_refusal_dashboard(limit=limit)

    def create_contract(
        self,
        *,
        name: str,
        licensor: str = "",
        territory_scope: str = "WORLD",
        starts_at: datetime,
        ends_at: datetime,
        status: str = "draft",
        notes: str = "",
        actor_id: str = "admin",
        request_id: str = "",
    ) -> dict:
        contract = self.repo.create_contract(
            name=name,
            licensor=licensor,
            territory_scope=territory_scope,
            starts_at=starts_at,
            ends_at=ends_at,
            status=status,
            notes=notes,
        )
        self.repo.record_audit(
            actor_type="admin",
            actor_id=actor_id,
            action="rights.contract.created",
            target_type="contract",
            target_id=str(contract["id"]),
            outcome="success",
            request_id=request_id,
        )
        return contract

    def list_contracts(self) -> list[dict]:
        return self.repo.list_contracts()

    # ------------------------------------------------------------------

    def record_access_fact(self, *, day, reason_code: str, allowed: bool) -> None:
        self.repo.record_access_fact(day, reason_code, allowed=allowed)

    def record_catalog_view(self, *, edition_id, day) -> None:
        from uuid import UUID

        self.repo.record_catalog_view(UUID(str(edition_id)), day)

    def list_access_facts(self, *, limit: int = 100) -> list[dict]:
        return self.repo.list_access_facts(limit=limit)
