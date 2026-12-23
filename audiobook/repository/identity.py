"""Repository: Identity."""
from __future__ import annotations

from datetime import datetime
from uuid import UUID

from psycopg import errors as pg_errors

from ..errors import ConflictError, NotFoundError
from ..ids import new_id, normalize_email
from .base import BaseRepository
from .columns import (
    DEVICES_COLUMNS,
    LISTENERS_COLUMNS,
    LISTENER_SESSIONS_COLUMNS,
)


class IdentityRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Identity and sessions
    # ------------------------------------------------------------------
    def create_listener(
        self,
        email: str,
        display_name: str = "",
        *,
        locale: str = "fr",
        timezone: str = "Europe/Paris",
    ) -> dict:
        normalized = normalize_email(email)
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO listeners
                      (id, email, email_normalized, display_name, locale, timezone)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    ON CONFLICT (email_normalized) DO UPDATE SET
                      display_name = CASE
                        WHEN listeners.display_name = '' THEN EXCLUDED.display_name
                        ELSE listeners.display_name
                      END,
                      updated_at = now()
                    RETURNING {LISTENERS_COLUMNS}
                    """,
                (new_id(), email.strip(), normalized, display_name, locale, timezone),
            )
            return cur.fetchone()

    def get_listener(self, listener_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {LISTENERS_COLUMNS} FROM listeners WHERE id = %s", (listener_id,))
            return cur.fetchone()

    def list_listeners(self, *, search: str = "", limit: int = 50, offset: int = 0) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            if search:
                cur.execute(
                    f"SELECT {LISTENERS_COLUMNS} FROM listeners "
                    "WHERE email ILIKE %s OR display_name ILIKE %s OR first_name ILIKE %s OR last_name ILIKE %s "
                    "ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (f"%{search}%", f"%{search}%", f"%{search}%", f"%{search}%", limit, offset),
                )
            else:
                cur.execute(
                    f"SELECT {LISTENERS_COLUMNS} FROM listeners ORDER BY created_at DESC LIMIT %s OFFSET %s",
                    (limit, offset),
                )
            return list(cur.fetchall())

    def suspend_listener(self, listener_id: UUID, *, reason: str = "") -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE listeners SET status='suspended', updated_at=now() WHERE id=%s AND status='active'",
                (listener_id,),
            )
            return cur.rowcount > 0

    def unsuspend_listener(self, listener_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE listeners SET status='active', updated_at=now() WHERE id=%s AND status='suspended'",
                (listener_id,),
            )
            return cur.rowcount > 0

    def get_listener_by_email(self, email: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {LISTENERS_COLUMNS} FROM listeners WHERE email_normalized = %s",
                (normalize_email(email),),
            )
            return cur.fetchone()

    def get_listener_by_identity(self, provider: str, subject: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT l.*, i.provider, i.subject
                    FROM listener_identities i
                    JOIN listeners l ON l.id = i.listener_id
                    WHERE i.provider = %s AND i.subject = %s
                    """,
                (provider, subject),
            )
            return cur.fetchone()

    def get_listener_by_aura_user_id(self, aura_user_id: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {LISTENERS_COLUMNS} FROM listeners WHERE aura_user_id = %s",
                (aura_user_id,),
            )
            return cur.fetchone()

    def link_listener_aura_user(self, listener_id: UUID, aura_user_id: str) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT aura_user_id FROM listeners WHERE id = %s FOR UPDATE",
                (listener_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("listener not found", code="LISTENER_NOT_FOUND")
            if row["aura_user_id"] not in (None, aura_user_id):
                raise ConflictError(
                    "listener already linked to another AURA account",
                    code="LISTENER_ALREADY_LINKED",
                )
            try:
                cur.execute(
                    f"UPDATE listeners SET aura_user_id = %s, updated_at = now() "
                    f"WHERE id = %s RETURNING {LISTENERS_COLUMNS}",
                    (aura_user_id, listener_id),
                )
            except pg_errors.UniqueViolation as exc:
                # uq_listeners_aura_user: the AURA account is already attached
                # to a different listener. A 409 with a clear message beats the
                # raw 500 a constraint violation would produce.
                raise ConflictError(
                    "this AURA account is already linked to another listener",
                    code="AURA_ACCOUNT_ALREADY_LINKED",
                ) from exc
            return cur.fetchone()

    def create_identity(self, listener_id: UUID, provider: str, subject: str) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    INSERT INTO listener_identities
                      (id, listener_id, provider, subject)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (provider, subject) DO NOTHING
                    """,
                (new_id(), listener_id, provider, subject),
            )

    def create_device(
        self, listener_id: UUID, name: str = "", platform: str = ""
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO devices (id, listener_id, name, platform, status, last_seen_at)
                    VALUES (%s, %s, %s, %s, 'active', now())
                    RETURNING {DEVICES_COLUMNS}
                    """,
                (new_id(), listener_id, name, platform),
            )
            return cur.fetchone()

    def get_device(self, device_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {DEVICES_COLUMNS} FROM devices WHERE id = %s", (device_id,))
            return cur.fetchone()

    def touch_device(self, device_id: UUID) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE devices SET last_seen_at = now() WHERE id = %s",
                (device_id,),
            )

    def create_session(
        self,
        listener_id: UUID,
        token_hash: str,
        csrf_hash: str,
        expires_at: datetime,
        device_id: UUID | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO listener_sessions
                      (id, listener_id, device_id, token_hash, csrf_hash, expires_at)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING {LISTENER_SESSIONS_COLUMNS}
                    """,
                (new_id(), listener_id, device_id, token_hash, csrf_hash, expires_at),
            )
            return cur.fetchone()

    def get_session_by_token_hash(self, token_hash: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT s.*, l.email, l.display_name, l.status AS listener_status,
                           l.locale, l.timezone, l.territory_code,
                           l.first_name, l.last_name, l.avatar_url, l.bio, l.marketing_opt_in
                    FROM listener_sessions s
                    JOIN listeners l ON l.id = s.listener_id
                    WHERE s.token_hash = %s
                    """,
                (token_hash,),
            )
            return cur.fetchone()

    def revoke_session(self, session_id: UUID) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE listener_sessions SET revoked_at = now() WHERE id = %s",
                (session_id,),
            )

    def touch_session(self, session_id: UUID) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE listener_sessions SET last_seen_at = now() WHERE id = %s",
                (session_id,),
            )


    # ------------------------------------------------------------------
    # Devices, profile, deletion (Lot 1 completion / D-10, D-11)
    # ------------------------------------------------------------------
    def list_devices(self, listener_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    SELECT {DEVICES_COLUMNS} FROM devices
                    WHERE listener_id = %s
                    ORDER BY created_at DESC
                    """,
                (listener_id,),
            )
            return list(cur.fetchall())

    def register_device(
        self,
        listener_id: UUID,
        *,
        name: str = "",
        platform: str = "",
        max_devices: int | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "SELECT id FROM listeners WHERE id = %s FOR UPDATE",
                (listener_id,),
            )
            if cur.fetchone() is None:
                raise NotFoundError("listener not found", code="LISTENER_NOT_FOUND")
            if max_devices is not None:
                cur.execute(
                    """
                        SELECT count(*) AS count FROM devices
                        WHERE listener_id = %s AND status = 'active'
                        """,
                    (listener_id,),
                )
                count = int(cur.fetchone()["count"])
                if count >= max_devices:
                    raise ConflictError(
                        "maximum devices reached",
                        code="TOO_MANY_DEVICES",
                        details={"limit": max_devices, "active": count},
                    )
            cur.execute(
                f"""
                    INSERT INTO devices
                      (id, listener_id, name, platform, status, last_seen_at)
                    VALUES (%s, %s, %s, %s, 'active', now())
                    RETURNING {DEVICES_COLUMNS}
                    """,
                (new_id(), listener_id, name, platform),
            )
            return cur.fetchone()

    def revoke_device(self, listener_id: UUID, device_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    UPDATE devices
                    SET status = 'revoked', revoked_at = now()
                    WHERE id = %s AND listener_id = %s AND status <> 'revoked'
                    RETURNING id
                    """,
                (device_id, listener_id),
            )
            row = cur.fetchone()
            if row is None:
                return False
            # Revoked devices must not keep renewing active playback leases.
            cur.execute(
                """
                    UPDATE playback_sessions
                    SET state = 'abandoned', active_lease_until = NULL,
                        version = version + 1
                    WHERE device_id = %s AND state = 'active'
                    """,
                (device_id,),
            )
            return True

    def update_listener(
        self,
        listener_id: UUID,
        *,
        display_name: str | None = None,
        first_name: str | None = None,
        last_name: str | None = None,
        avatar_url: str | None = None,
        bio: str | None = None,
        marketing_opt_in: bool | None = None,
        locale: str | None = None,
        timezone: str | None = None,
        territory_code: str | None = None,
    ) -> dict:
        fields = []
        values = []
        if display_name is not None:
            fields.append("display_name = %s")
            values.append(display_name)
        if first_name is not None:
            fields.append("first_name = %s")
            values.append(first_name)
        if last_name is not None:
            fields.append("last_name = %s")
            values.append(last_name)
        if avatar_url is not None:
            fields.append("avatar_url = %s")
            values.append(avatar_url)
        if bio is not None:
            fields.append("bio = %s")
            values.append(bio)
        if marketing_opt_in is not None:
            fields.append("marketing_opt_in = %s")
            values.append(bool(marketing_opt_in))
        if locale is not None:
            fields.append("locale = %s")
            values.append(locale)
        if timezone is not None:
            fields.append("timezone = %s")
            values.append(timezone)
        if territory_code is not None:
            fields.append("territory_code = %s")
            values.append(territory_code)
        if not fields:
            listener = self.get_listener(listener_id)
            if listener is None:
                raise NotFoundError("listener not found", code="LISTENER_NOT_FOUND")
            return listener
        fields.append("updated_at = now()")
        values.extend([listener_id])
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE listeners SET {', '.join(fields)} WHERE id = %s RETURNING {LISTENERS_COLUMNS}",
                tuple(values),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("listener not found", code="LISTENER_NOT_FOUND")
            return row

    def request_listener_deletion(self, listener_id: UUID) -> dict:
        with (
            self.db.transaction() as conn,
            conn.cursor() as cur,
        ):
            cur.execute(
                f"""
                UPDATE listeners
                SET status = 'pending_deletion',
                    deletion_requested_at = COALESCE(deletion_requested_at, now()),
                    updated_at = now()
                WHERE id = %s AND status IN ('active', 'suspended')
                RETURNING {LISTENERS_COLUMNS}
                """,
                (listener_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "listener cannot be moved to pending deletion",
                    code="DELETION_REQUEST_REJECTED",
                )
            cur.execute(
                "UPDATE listener_sessions SET revoked_at = now() WHERE listener_id = %s AND revoked_at IS NULL",
                (listener_id,),
            )
            cur.execute(
                """
                UPDATE playback_sessions
                SET state = 'abandoned', active_lease_until = NULL,
                    version = version + 1
                WHERE listener_id = %s AND state = 'active'
                """,
                (listener_id,),
            )
            self._enqueue(
                cur,
                aggregate_type="listener",
                aggregate_id=str(listener_id),
                event_type="listener.deletion.requested",
                payload={"listener_id": str(listener_id)},
            )
            return row

    def cancel_listener_deletion(self, listener_id: UUID) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE listeners
                    SET status = 'active', deletion_requested_at = NULL, updated_at = now()
                    WHERE id = %s AND status = 'pending_deletion'
                    RETURNING {LISTENERS_COLUMNS}
                    """,
                (listener_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "listener is not pending deletion",
                    code="DELETION_CANCEL_REJECTED",
                )
            self._enqueue(
                cur,
                aggregate_type="listener",
                aggregate_id=str(listener_id),
                event_type="listener.deletion.canceled",
                payload={"listener_id": str(listener_id)},
            )
            return row

    def list_auth_sessions(self, listener_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT id, listener_id, device_id, expires_at, revoked_at,
                           created_at, last_seen_at
                    FROM listener_sessions
                    WHERE listener_id = %s
                    ORDER BY created_at DESC
                    """,
                (listener_id,),
            )
            return list(cur.fetchall())

    def revoke_auth_session(self, listener_id: UUID, session_id: UUID) -> bool:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    UPDATE listener_sessions SET revoked_at = now()
                    WHERE id = %s AND listener_id = %s AND revoked_at IS NULL
                    RETURNING id
                    """,
                (session_id, listener_id),
            )
            return cur.fetchone() is not None
