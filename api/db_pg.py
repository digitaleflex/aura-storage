"""PostgreSQL catalogue implementing the same Repository interface as db.py (#19)."""
import os
import threading
import time
from contextlib import contextmanager, suppress
from pathlib import Path

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from . import ids, listen_events
from .auth import new_token, session_key
from .db_base import BaseRepository
from .db_columns import (
    APPLICATIONS_COLUMNS,
    AUDIO_CLASSIFICATION_JOBS_COLUMNS,
    BUCKETS_COLUMNS,
    COLLECTIONS_COLUMNS,
    FOLDERS_COLUMNS,
    FOLDER_SHARES_COLUMNS,
    IMPORT_JOBS_COLUMNS,
    LISTEN_PLAYLISTS_COLUMNS,
    MEDIA_JOBS_COLUMNS,
    OBJECTS_COLUMNS,
    OBJECT_REVISIONS_COLUMNS,
    OBJECT_SHARES_COLUMNS,
    OBJECT_USAGE_MONTHLY_COLUMNS,
    PAYMENT_EVENTS_COLUMNS,
    PAYMENT_ORDERS_COLUMNS,
    PUBLIC_ACCESS_GRANTS_COLUMNS,
    SERVICE_IDENTITIES_COLUMNS,
    SESSIONS_COLUMNS,
    SPACES_COLUMNS,
    SPACE_QUOTAS_COLUMNS,
    SPACE_USAGE_MONTHLY_COLUMNS,
    SSO_CODES_COLUMNS,
    SUBSCRIPTION_ENTITLEMENTS_COLUMNS,
    SUBSCRIPTIONS_COLUMNS,
    TRANSFER_RECORDS_COLUMNS,
    USERS_COLUMNS,
)
from .migrations import (
    DEFAULT_APPLICATION_NAME,
    DEFAULT_ENVIRONMENT,
    DEFAULT_SPACE_NAME,
    apply_migrations,
)
from .object_query import build_object_where, order_clause
from .subscription_plans import next_period, payment_precheck
from .transfer import (
    TRANSFER_RECORD_STATUSES,
    build_transfer_where,
    sanitize_transfer_error,
)

SCHEMA = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")


class Repository(BaseRepository):
    """PostgreSQL catalogue backed by a bounded, shared connection pool (#325).

    The old implementation held one connection per process and serialized every
    method with ``@synchronized``. The pool gives each worker thread its own
    checkout (with a bounded acquisition timeout), so uploads, commits and URL
    issuance no longer queue behind one connection. ``self.conn`` remains a
    compatibility handle for bootstrap migrations and the few legacy callers
    that issue raw statements; hot-path methods use ``_connection()``.
    """

    dialect = "postgres"
    ph = "%s"

    def __init__(
        self, dsn: str, pool_min: int | None = None,
        pool_max: int | None = None, pool_timeout: float | None = None,
    ):
        # Same environment contract as api/config.py, but read locally so the
        # repository stays importable in standalone parity tests (no full API
        # environment required).
        min_size = int(os.environ.get("AURA_DB_POOL_MIN", "2")) if pool_min is None else int(pool_min)
        max_size = int(os.environ.get("AURA_DB_POOL_MAX", "10")) if pool_max is None else int(pool_max)
        timeout = float(os.environ.get("AURA_DB_POOL_TIMEOUT", "5")) if pool_timeout is None else float(pool_timeout)
        if min_size < 1 or max_size < min_size or timeout <= 0:
            raise RuntimeError("invalid PostgreSQL pool configuration")
        self.pool_min = min_size
        self.pool_max = max_size
        self.pool_timeout = timeout
        self._local = threading.local()
        # A few endpoints still use a process-local admission lock (upload
        # intents); keep the same attribute as the SQLite repository so the
        # PostgreSQL backend follows identical code paths.
        self._lock = threading.RLock()
        self._timeout_lock = threading.Lock()
        self._timeouts = 0
        # One dedicated connection for schema bootstrap/legacy raw callers. It is
        # never used by the repository methods below, so the pool limits stay
        # meaningful (total backend connections = pool_size + 1).
        self.conn = psycopg.connect(dsn, row_factory=dict_row, autocommit=True)
        self.pool = ConnectionPool(
            conninfo=dsn,
            min_size=min_size,
            max_size=max_size,
            timeout=timeout,
            open=True,
            name="aura-catalogue",
            kwargs={"row_factory": dict_row, "autocommit": True},
        )
        with self.pool.connection() as conn:
            with conn.cursor() as cur:
                cur.execute(SCHEMA)
            apply_migrations(conn, "postgres")

    @contextmanager
    def _connection(self):
        """Check out a pool connection for one operation.

        If a transaction has pinned a connection to this thread, reuse it so
        multi-statement operations stay atomic and nested calls share it.
        """
        pinned = getattr(self._local, "conn", None)
        if pinned is not None:
            yield pinned
            return
        try:
            conn = self.pool.getconn()
        except Exception:
            with self._timeout_lock:
                self._timeouts += 1
            raise
        try:
            yield conn
        except BaseException:
            with suppress(Exception):
                conn.close()
            self.pool.putconn(conn)
            raise
        else:
            self.pool.putconn(conn)

    @contextmanager
    def _transaction(self):
        with self._connection() as conn:
            previous = getattr(self._local, "conn", None)
            self._local.conn = conn
            try:
                with conn.transaction():
                    yield
            finally:
                self._local.conn = previous

    def pool_metrics(self) -> dict:
        """Bounded pool figures for logs/monitoring (no DSN, no credentials)."""
        stats = self.pool.get_stats()
        acquisitions = int(stats.get("requests_num") or 0)
        waited_ms = float(stats.get("requests_wait_ms") or 0)
        return {
            "min": int(stats.get("pool_min", self.pool_min)),
            "max": int(stats.get("pool_max", self.pool_max)),
            "size": int(stats.get("pool_size") or 0),
            "available": int(stats.get("pool_available") or 0),
            "waiting": int(stats.get("requests_waiting") or 0),
            "acquisitions": acquisitions,
            "queued": int(stats.get("requests_queued") or 0),
            "timeouts": self._timeouts,
            "avg_acquire_ms": round(waited_ms / acquisitions, 2) if acquisitions else 0.0,
            "opens": int(stats.get("connections_num") or 0),
            "open_ms_total": int(stats.get("connections_ms") or 0),
            "usage_ms_total": int(stats.get("usage_ms") or 0),
        }

    def close_pool(self) -> None:
        """Release pool connections (used by tests and clean process shutdown)."""
        self.pool.close()

    def now(self) -> int:
        return int(time.time())

    def new_id(self) -> str:
        return ids.new_id()

    def _one(self, sql: str, params: tuple = ()) -> dict | None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchone()

    def _all(self, sql: str, params: tuple = ()) -> list:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall()

    def _run(self, sql: str, params: tuple = ()) -> int:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.rowcount

    def _run_many(self, sql: str, params_seq) -> None:
        with self._connection() as conn, conn.cursor() as cur:
            cur.executemany(sql, params_seq)

    # -- users ------------------------------------------------------------
    def get_user_by_name(self, username: str) -> dict | None:
        return self._one(f"SELECT {USERS_COLUMNS} FROM users WHERE username = %s", (username,))

    def get_user(self, uid: str) -> dict | None:
        return self._one(f"SELECT {USERS_COLUMNS} FROM users WHERE id = %s", (uid,))

    def get_user_by_oauth(self, provider: str, subject: str) -> dict | None:
        return self._one(
            f"SELECT {USERS_COLUMNS} FROM users WHERE oauth_provider = %s AND oauth_sub = %s",
            (provider, subject),
        )

    def get_public_user_by_email(self, email: str) -> dict | None:
        """The oldest public-portal account using this (lower-cased) address."""
        return self._one(
            f"SELECT {USERS_COLUMNS} FROM users WHERE role = 'public' AND lower(email) = %s "
            "ORDER BY created_at LIMIT 1", (email.lower(),),
        )

    # -- e-mail sign-in links ---------------------------------------------
    def create_login_link(self, token_hash: str, email: str, now: int, expires_at: int) -> None:
        self._run("DELETE FROM login_links WHERE expires_at < %s", (now - 86400,))
        self._run(
            "INSERT INTO login_links (token_hash, email, created_at, expires_at) "
            "VALUES (%s, %s, %s, %s)", (token_hash, email, now, expires_at),
        )

    def peek_login_link(self, token_hash: str, now: int) -> bool:
        return self._one(
            "SELECT 1 AS ok FROM login_links WHERE token_hash = %s AND used_at IS NULL "
            "AND expires_at > %s", (token_hash, now),
        ) is not None

    def consume_login_link(self, token_hash: str, now: int) -> str | None:
        row = self._one(
            "UPDATE login_links SET used_at = %s WHERE token_hash = %s "
            "AND used_at IS NULL AND expires_at > %s RETURNING email",
            (now, token_hash, now),
        )
        return row["email"] if row else None

    # -- cross-origin SSO codes -------------------------------------------
    def create_sso_code(
        self, code_hash: str, user_id: str, client_id: str,
        redirect_uri: str, now: int, expires_at: int,
    ) -> None:
        with self._transaction():
            self._run("DELETE FROM sso_codes WHERE expires_at < %s", (now,))
            self._run(
                "INSERT INTO sso_codes (code_hash, user_id, client_id, redirect_uri, "
                "created_at, expires_at) VALUES (%s, %s, %s, %s, %s, %s)",
                (code_hash, user_id, client_id, redirect_uri, now, expires_at),
            )

    def consume_sso_code(
        self, code_hash: str, client_id: str, redirect_uri: str, now: int,
    ) -> dict | None:
        """Use a code once, atomically: the row is locked until it is marked used."""
        with self._transaction():
            row = self._one(
                f"SELECT {SSO_CODES_COLUMNS} FROM sso_codes WHERE code_hash = %s AND client_id = %s "
                "AND redirect_uri = %s AND used_at IS NULL AND expires_at > %s "
                "FOR UPDATE",
                (code_hash, client_id, redirect_uri, now),
            )
            if row is None:
                return None
            self._run(
                "UPDATE sso_codes SET used_at = %s "
                "WHERE code_hash = %s AND used_at IS NULL",
                (now, code_hash),
            )
            return row

    def create_oauth_user(
        self, username: str, pass_hash: str, provider: str, subject: str,
        email: str, role: str = "public", plan: str = "free",
    ) -> str:
        """PostgreSQL mirror of the SQLite public-portal user creation."""
        uid = self.new_id()
        application_id, space_id = self.default_scope()
        self._run(
            "INSERT INTO users (id, username, pass_hash, created_at, role, "
            "application_id, space_id, oauth_provider, oauth_sub, email, plan) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (uid, username, pass_hash, self.now(), role, application_id,
             space_id, provider, subject, email, plan),
        )
        return uid

    def set_user_plan(self, uid: str, plan: str) -> None:
        """PostgreSQL mirror of ``Repository.set_user_plan``."""
        self._run("UPDATE users SET plan = %s WHERE id = %s", (plan, uid))

    def create_user(
        self, username: str, pass_hash: str, role: str = "user",
        space_id: str | None = None, application_id: str | None = None,
    ) -> str:
        uid = self.new_id()
        application_id, space_id = self.default_scope(application_id, space_id)
        self._run(
            "INSERT INTO users (id, username, pass_hash, created_at, role, "
            "application_id, space_id) VALUES (%s, %s, %s, %s, %s, %s, %s)",
            (uid, username, pass_hash, self.now(), role, application_id, space_id),
        )
        return uid

    def ensure_admin(self, uid: str) -> None:
        application_id, space_id = self.default_scope()
        self._run("UPDATE users SET role = 'admin' WHERE id = %s", (uid,))
        self._run(
            "UPDATE users SET application_id = %s WHERE id = %s AND application_id IS NULL",
            (application_id, uid),
        )
        self._run(
            "UPDATE users SET space_id = %s WHERE id = %s AND space_id IS NULL",
            (space_id, uid),
        )

    def update_user_display_name(self, uid: str, display_name: str) -> None:
        self._run(
            "UPDATE users SET display_name = %s WHERE id = %s",
            (display_name, uid),
        )

    def get_user_preferences(self, uid: str) -> dict:
        """Raw stored preference columns; parsing lives in the use-case."""
        row = self._one(
            "SELECT pref_languages, pref_categories, pref_duration, pref_country, "
            "pref_book_styles, pref_occupation, pref_gender, pref_reco_hidden "
            "FROM users WHERE id = %s",
            (uid,),
        )
        return dict(row) if row else {}

    def update_user_preferences(
        self, uid: str, languages: str, categories: str, duration: str,
        country: str = "", book_styles: str = "", occupation: str = "", gender: str = "",
        reco_hidden: str | None = None,
    ) -> None:
        if reco_hidden is None:
            self._run(
                "UPDATE users SET pref_languages = %s, pref_categories = %s, pref_duration = %s, "
                "pref_country = %s, pref_book_styles = %s, pref_occupation = %s, pref_gender = %s "
                "WHERE id = %s",
                (languages, categories, duration, country, book_styles, occupation, gender, uid),
            )
        else:
            self._run(
                "UPDATE users SET pref_languages = %s, pref_categories = %s, pref_duration = %s, "
                "pref_country = %s, pref_book_styles = %s, pref_occupation = %s, pref_gender = %s, "
                "pref_reco_hidden = %s WHERE id = %s",
                (languages, categories, duration, country, book_styles, occupation, gender,
                 reco_hidden, uid),
            )

    def delete_public_account(self, uid: str) -> None:
        """Delete a public portal account and its portal-owned data."""
        # Events stay append-only for aggregate history but are anonymised:
        # no event can be linked back to the deleted visitor (#320).
        self._run(
            "UPDATE listen_events SET user_id = NULL, anonymized_at = %s WHERE user_id = %s",
            (int(time.time()), uid),
        )
        self._run("DELETE FROM listen_progress WHERE user_id = %s", (uid,))
        self._run("DELETE FROM listen_goals WHERE user_id = %s", (uid,))
        self._run("DELETE FROM listen_favorites WHERE user_id = %s", (uid,))
        self._run("DELETE FROM listen_bookmarks WHERE user_id = %s", (uid,))
        self._run(
            "DELETE FROM listen_playlist_items WHERE playlist_id IN "
            "(SELECT id FROM listen_playlists WHERE user_id = %s)", (uid,)
        )
        self._run("DELETE FROM listen_playlists WHERE user_id = %s", (uid,))
        self._run("DELETE FROM sessions WHERE user_id = %s", (uid,))
        self._run(
            "DELETE FROM users WHERE id = %s AND role = 'public'", (uid,)
        )

    # -- default tenant ---------------------------------------------------
    def get_default_space(self, application_id: str) -> dict | None:
        """The seeded default space of ``application_id`` (name + environment)."""
        return self._one(
            f"SELECT {SPACES_COLUMNS} FROM spaces WHERE application_id = %s AND name = %s "
            "AND environment = %s ORDER BY created_at LIMIT 1",
            (application_id, DEFAULT_SPACE_NAME, DEFAULT_ENVIRONMENT),
        )

    def default_scope(
        self,
        application_id: str | None = None,
        space_id: str | None = None,
    ) -> tuple[str | None, str | None]:
        """Resolve the seeded default application/space ids for a new row.

        Ids are generated UUID v4 values, not constants, so they are looked up by
        the seed names (``aura`` / ``default`` / ``prod``) and only used to fill a
        missing argument. Either element stays ``None`` if the seed row is absent.
        """
        if not application_id:
            application = self.get_application_by_name(DEFAULT_APPLICATION_NAME)
            application_id = application["id"] if application else None
        if not space_id and application_id:
            space = self.get_default_space(application_id)
            space_id = space["id"] if space else None
        return application_id, space_id

    # -- sessions ---------------------------------------------------------
    def create_session(self, user_id: str, csrf: str, expires_at: int) -> str:
        """Create a session and return its opaque cookie token.

        Only ``session_key(token)`` is stored (row ``id``); the clear token
        exists solely in the returned value and the client cookie. Expired rows
        are pruned here so the table cannot grow without bound.
        """
        token = new_token(32)
        self._run("DELETE FROM sessions WHERE expires_at <= %s", (self.now(),))
        self._run(
            "INSERT INTO sessions (id, user_id, csrf, expires_at) VALUES (%s, %s, %s, %s)",
            (session_key(token), user_id, csrf, expires_at),
        )
        return token

    def get_session(self, token: str) -> dict | None:
        """Look a session up by its cookie token (hashed before the query)."""
        return self._one(
            f"SELECT {SESSIONS_COLUMNS} FROM sessions WHERE id = %s AND expires_at > %s",
            (session_key(token), self.now()),
        )

    # -- public portal listening position --------------------------------
    def get_progress_map(self, user_id: str, object_ids: list) -> dict:
        if not object_ids:
            return {}
        marks = ",".join("%s" for _ in object_ids)
        rows = self._all(
            "SELECT object_id, position_seconds FROM listen_progress "
            "WHERE user_id = %s AND object_id IN (" + marks + ")",
            (user_id, *object_ids),
        )
        return {r["object_id"]: float(r["position_seconds"]) for r in rows}

    def get_progress_meta_map(self, user_id: str, object_ids: list) -> dict:
        """Position, device and time of each book's resume point (#506)."""
        if not object_ids:
            return {}
        marks = ",".join("%s" for _ in object_ids)
        rows = self._all(
            "SELECT object_id, position_seconds, updated_at, device "
            "FROM listen_progress WHERE user_id = %s AND object_id IN (" + marks + ")",
            (user_id, *object_ids),
        )
        return {r["object_id"]: dict(r) for r in rows}

    def list_listen_favorites(self, user_id: str, limit: int = 100) -> list:
        return [dict(r) for r in self._all(
            "SELECT f.object_id, f.created_at, o.display_name, o.duration_seconds, "
            "o.public_slug AS slug, o.cover_key "
            "FROM listen_favorites f JOIN objects o ON o.id = f.object_id "
            "WHERE f.user_id = %s AND o.published_at IS NOT NULL AND o.status = 'available' "
            "ORDER BY f.created_at DESC LIMIT %s",
            (user_id, int(limit)),
        )]

    def list_listen_progress(self, user_id: str, limit: int = 10) -> list:
        return [dict(r) for r in self._all(
            "SELECT p.object_id, p.position_seconds, p.updated_at, p.finished_at, p.dismissed_at, p.device, "
            "o.display_name, o.duration_seconds, o.public_slug AS slug, o.cover_key "
            "FROM listen_progress p JOIN objects o ON o.id = p.object_id "
            "WHERE p.user_id = %s AND o.published_at IS NOT NULL AND o.status = 'available' "
            "ORDER BY p.updated_at DESC LIMIT %s",
            (user_id, int(limit)),
        )]

    def prune_listen_events_batch(self, cutoff: int, batch: int) -> int:
        size = max(1, int(batch))
        return self._run(
            "DELETE FROM listen_events WHERE event_id IN "
            "(SELECT event_id FROM listen_events WHERE created_at < %s "
            "ORDER BY created_at LIMIT %s FOR UPDATE SKIP LOCKED)",
            (int(cutoff), size),
        )

    def prune_listen_progress_batch(self, cutoff: int, batch: int) -> int:
        size = max(1, int(batch))
        return self._run(
            "DELETE FROM listen_progress WHERE ctid IN "
            "(SELECT ctid FROM listen_progress WHERE updated_at < %s "
            "ORDER BY updated_at LIMIT %s FOR UPDATE SKIP LOCKED)",
            (int(cutoff), size),
        )

    # -- append-only listening events (#320) ------------------------------
    def record_listen_event(
        self, user_id: str, object_id: str, kind: str, position_seconds: float,
        delta_seconds: float, now: int, client_event_id: str = "",
    ) -> bool:
        """Insert one idempotent event; False means it was already recorded."""
        eid = listen_events.event_id(
            user_id, object_id, kind, position_seconds, now, client_event_id
        )
        return self._run(
            "INSERT INTO listen_events "
            "(event_id, user_id, object_id, kind, position_seconds, delta_seconds, "
            "created_at, anonymized_at) VALUES (%s, %s, %s, %s, %s, %s, %s, NULL) "
            "ON CONFLICT (event_id) DO NOTHING",
            (eid, user_id, object_id, kind, max(0.0, float(position_seconds)),
             max(0.0, float(delta_seconds)), int(now)),
        ) == 1

    def last_listen_event_at(self, user_id: str, object_id: str) -> int:
        row = self._one_required(
            "SELECT COALESCE(MAX(created_at), 0) AS t FROM listen_events "
            "WHERE user_id = %s AND object_id = %s", (user_id, object_id),
        )
        return int(row["t"] or 0)

    def list_co_listening_rows(self) -> list:
        """(object_id, user_id) for books listened past 10% (#510), no N+1."""
        rows = self._all(
            "SELECT p.object_id, p.user_id FROM listen_progress p "
            "JOIN objects o ON o.id = p.object_id "
            "WHERE o.published_at IS NOT NULL AND o.status = 'available' "
            "AND o.duration_seconds > 0 "
            "AND p.position_seconds >= 0.1 * o.duration_seconds",
        )
        return [dict(row) for row in rows]

    def top_listened_objects(self, since_ts: int, limit: int = 12) -> list:
        """Most listened books since ``since_ts``, for anonymous home rows (#527)."""
        rows = self._all(
            "SELECT object_id, SUM(delta_seconds) AS seconds FROM listen_events "
            "WHERE created_at >= %s GROUP BY object_id "
            "ORDER BY seconds DESC, object_id LIMIT %s",
            (int(since_ts), int(limit)),
        )
        return [str(r["object_id"]) for r in rows]

    # -- portal search queries (#489) -------------------------------------
    def log_search_query(self, query: str, results_count: int, created_at: int | None = None) -> None:
        ts = int(created_at if created_at is not None else time.time())
        count = int(results_count or 0)
        self._run(
            "INSERT INTO search_queries (id, query, results_count, result_count, "
            "created_at, timestamp) VALUES (%s, %s, %s, %s, %s, %s)",
            (ids.new_id(), str(query or "")[:240], count, count, ts, ts),
        )

    def search_query_stats(self, limit: int = 20) -> dict:
        top_rows = self._all(
            "SELECT query, COUNT(*) AS count, COALESCE(SUM(results_count), 0) AS total_results, "
            "MAX(created_at) AS last_at FROM search_queries GROUP BY query "
            "ORDER BY count DESC, query LIMIT %s", (int(limit),),
        )
        zero_rows = self._all(
            "SELECT query, COUNT(*) AS count, MAX(created_at) AS last_at FROM search_queries "
            "WHERE results_count = 0 GROUP BY query ORDER BY count DESC, query LIMIT %s",
            (int(limit),),
        )
        total = self._one("SELECT COUNT(*) AS c FROM search_queries")
        return {
            "top": [
                {"query": r["query"], "count": int(r["count"]),
                 "results_count": int(r["total_results"] or 0),
                 "total_results": int(r["total_results"] or 0),
                 "last_at": int(r["last_at"] or 0),
                 "created_at": int(r["last_at"] or 0),
                 "timestamp": int(r["last_at"] or 0)}
                for r in top_rows
            ],
            "zero_results": [
                {"query": r["query"], "count": int(r["count"]),
                 "results_count": 0,
                 "last_at": int(r["last_at"] or 0),
                 "created_at": int(r["last_at"] or 0),
                 "timestamp": int(r["last_at"] or 0)}
                for r in zero_rows
            ],
            "total_queries": int((total or {}).get("c") or 0),
        }

    def listening_seconds_by_hour(self, user_id: str, since_ts: int) -> list[tuple[int, float]]:
        """Measured seconds per UTC hour: one bounded read for the dashboard."""
        rows = self._all(
            "SELECT (created_at / 3600) * 3600 AS hour, SUM(delta_seconds) AS seconds "
            "FROM listen_events WHERE user_id = %s AND created_at >= %s "
            "GROUP BY hour ORDER BY hour",
            (user_id, int(since_ts)),
        )
        return [(int(r["hour"]), float(r["seconds"] or 0.0)) for r in rows]

    def listening_seconds_by_object(self, user_id: str, since_ts: int) -> list[tuple[str, float]]:
        """Measured seconds per book since ``since_ts`` (#444 themes)."""
        rows = self._all(
            "SELECT object_id, SUM(delta_seconds) AS seconds FROM listen_events "
            "WHERE user_id = %s AND created_at >= %s GROUP BY object_id",
            (user_id, int(since_ts)),
        )
        return [(str(r["object_id"]), float(r["seconds"] or 0.0)) for r in rows]

    def listening_seconds_by_day(self, user_id: str, since_ts: int) -> list[tuple[int, float]]:
        rows = self._all(
            "SELECT created_at, delta_seconds FROM listen_events "
            "WHERE user_id = %s AND created_at >= %s ORDER BY created_at",
            (user_id, int(since_ts)),
        )
        return [(int(r["created_at"]), float(r["delta_seconds"] or 0.0)) for r in rows]

    def listening_totals(self, user_id: str, now: int, retention_seconds: int) -> dict:
        """Prune expired events, then project one visitor's measured totals."""
        cutoff = int(now) - max(0, int(retention_seconds))
        row = self._one_required(
            "SELECT COALESCE(SUM(delta_seconds), 0) AS listened, "
            "COALESCE(SUM(CASE WHEN kind = 'start' THEN 1 ELSE 0 END), 0) AS starts, "
            "COALESCE(SUM(CASE WHEN kind = 'end' THEN 1 ELSE 0 END), 0) AS ends, "
            "COUNT(*) AS samples, COALESCE(MAX(created_at), 0) AS last_at "
            "FROM listen_events WHERE user_id = %s AND created_at >= %s",
            (user_id, cutoff),
        )
        return {
            "listened_seconds": int(float(row["listened"])),
            "starts": int(row["starts"]),
            "ends": int(row["ends"]),
            "samples": int(row["samples"]),
            "last_event_at": int(row["last_at"]),
        }

    def portal_stats(self, period: str, available: str) -> dict:
        """Aggregate portal figures per published book: no visitor is identifiable."""
        books = self._all(
            "SELECT o.id, o.display_name, o.duration_seconds, "
            "COALESCE(p.listeners, 0) AS listeners, "
            "COALESCE(p.completed, 0) AS completed, "
            "COALESCE(f.favorites, 0) AS favorites, "
            "COALESCE(u.views, 0) AS views_month "
            "FROM objects o "
            "LEFT JOIN ("
            "  SELECT p.object_id, "
            "    SUM(CASE WHEN p.position_seconds > 0 THEN 1 ELSE 0 END) AS listeners, "
            "    SUM(CASE WHEN o.duration_seconds > 0 AND p.position_seconds >= 0.9 * o.duration_seconds THEN 1 ELSE 0 END) AS completed "
            "  FROM listen_progress p JOIN objects o ON o.id = p.object_id GROUP BY p.object_id"
            ") p ON p.object_id = o.id "
            "LEFT JOIN ("
            "  SELECT object_id, COUNT(*) AS favorites FROM listen_favorites GROUP BY object_id"
            ") f ON f.object_id = o.id "
            "LEFT JOIN object_usage_monthly u ON u.object_id = o.id AND u.period = %s "
            "WHERE o.published_at IS NOT NULL AND o.status = %s",
            (period, available),
        )
        accounts = self._one_required("SELECT COUNT(*) AS n FROM users WHERE role = 'public'")["n"]
        return {"books": [dict(b) for b in books], "accounts": accounts}

    # -- private playlists (issue #302) ------------------------------------
    def list_listen_playlists(self, user_id: str) -> list:
        return self._all(
            "SELECT p.*, (SELECT COUNT(*) FROM listen_playlist_items i "
            "WHERE i.playlist_id = p.id) AS item_count "
            "FROM listen_playlists p WHERE p.user_id = %s "
            "ORDER BY p.updated_at DESC", (user_id,),
        )

    def create_listen_playlist(self, user_id: str, name: str, now: int) -> dict:
        pid = self.new_id()
        self._run(
            "INSERT INTO listen_playlists (id, user_id, name, created_at, updated_at) "
            "VALUES (%s,%s,%s,%s,%s)", (pid, user_id, name, now, now),
        )
        return {"id": pid, "name": name, "item_count": 0}

    def rename_listen_playlist(self, user_id: str, pid: str, name: str, now: int) -> bool:
        return self._run(
            "UPDATE listen_playlists SET name = %s, updated_at = %s "
            "WHERE id = %s AND user_id = %s", (name, now, pid, user_id),
        ) == 1

    def delete_listen_playlist(self, user_id: str, pid: str) -> bool:
        self._run(
            "DELETE FROM listen_playlist_items WHERE playlist_id = %s "
            "AND playlist_id IN (SELECT id FROM listen_playlists WHERE user_id = %s)",
            (pid, user_id),
        )
        return self._run(
            "DELETE FROM listen_playlists WHERE id = %s AND user_id = %s", (pid, user_id),
        ) == 1

    def get_listen_playlist(self, user_id: str, pid: str):
        return self._one(
            f"SELECT {LISTEN_PLAYLISTS_COLUMNS} FROM listen_playlists WHERE id = %s AND user_id = %s", (pid, user_id),
        )

    def list_listen_playlist_items(self, pid: str) -> list:
        return self._all(
            "SELECT object_id, position FROM listen_playlist_items "
            "WHERE playlist_id = %s ORDER BY position ASC", (pid,),
        )

    def list_user_playlist_books(self, user_id: str) -> list:
        """All books of a visitor's playlists in one query, in list order (#447)."""
        rows = self._all(
            "SELECT p.id AS playlist_id, i.object_id, i.position, o.display_name, "
            "o.duration_seconds, o.public_slug AS slug, o.cover_key "
            "FROM listen_playlists p "
            "JOIN listen_playlist_items i ON i.playlist_id = p.id "
            "JOIN objects o ON o.id = i.object_id "
            "WHERE p.user_id = %s AND o.published_at IS NOT NULL AND o.status = 'available' "
            "ORDER BY p.id, i.position",
            (user_id,),
        )
        return [dict(row) for row in rows]

    def reorder_listen_playlist_items(self, pid: str, object_ids: list, now: int) -> bool:
        """Rewrite positions when object_ids is exactly the current set (#447)."""
        current = [row["object_id"] for row in self.list_listen_playlist_items(pid)]
        if sorted(current) != sorted(object_ids) or len(set(object_ids)) != len(object_ids):
            return False
        with self.conn.transaction():
            for position, oid in enumerate(object_ids):
                self._run(
                    "UPDATE listen_playlist_items SET position = %s "
                    "WHERE playlist_id = %s AND object_id = %s",
                    (position, pid, oid),
                )
            self._run(
                "UPDATE listen_playlists SET updated_at = %s WHERE id = %s", (now, pid)
            )
        return True

        
    def add_listen_playlist_item(self, pid: str, object_id: str, position: int, now: int) -> bool:
        added = self._run(
            "INSERT INTO listen_playlist_items (playlist_id, object_id, position) "
            "VALUES (%s,%s,%s) ON CONFLICT(playlist_id, object_id) DO NOTHING",
            (pid, object_id, position),
        ) == 1
        if added:
            self._run(
                "UPDATE listen_playlists SET updated_at = %s WHERE id = %s", (now, pid)
            )
        return added

    def remove_listen_playlist_item(self, pid: str, object_id: str, now: int) -> bool:
        removed = self._run(
            "DELETE FROM listen_playlist_items WHERE playlist_id = %s AND object_id = %s",
            (pid, object_id),
        ) == 1
        if removed:
            self._run(
                "UPDATE listen_playlists SET updated_at = %s WHERE id = %s", (now, pid)
            )
        return removed

    def get_favorite_ids(self, user_id: str, object_ids: list) -> set:
        """Which of ``object_ids`` the visitor has put in their favourites."""
        if not object_ids:
            return set()
        return {r["object_id"] for r in self._all(
            "SELECT object_id FROM listen_favorites "
            "WHERE user_id = %s AND object_id = ANY(%s)",
            (user_id, list(object_ids)),
        )}

    def set_favorite(self, user_id: str, object_id: str, favorite: bool, now: int) -> None:
        if favorite:
            self._run(
                "INSERT INTO listen_favorites (user_id, object_id, created_at) "
                "VALUES (%s, %s, %s) ON CONFLICT (user_id, object_id) DO NOTHING",
                (user_id, object_id, now),
            )
        else:
            self._run(
                "DELETE FROM listen_favorites WHERE user_id = %s AND object_id = %s",
                (user_id, object_id),
            )

    def get_progress_entry(self, user_id: str, object_id: str) -> dict | None:
        return self._one(
            "SELECT position_seconds, updated_at, client_ts, device FROM listen_progress "
            "WHERE user_id = %s AND object_id = %s", (user_id, object_id),
        )

    def save_progress(
        self, user_id: str, object_id: str, position_seconds: float, now: int,
        client_ts: int | None = None, device: str = "",
    ) -> None:
        # The most recent client timestamp wins (#506); see the SQLite twin.
        stamp = int(client_ts if client_ts is not None else now)
        self._run(
            "INSERT INTO listen_progress "
            "(user_id, object_id, position_seconds, updated_at, client_ts, device) "
            "VALUES (%s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (user_id, object_id) DO UPDATE SET "
            "position_seconds = EXCLUDED.position_seconds, "
            "updated_at = EXCLUDED.updated_at, dismissed_at = NULL, "
            "client_ts = EXCLUDED.client_ts, device = EXCLUDED.device "
            "WHERE listen_progress.client_ts IS NULL "
            "OR EXCLUDED.client_ts >= listen_progress.client_ts",
            (user_id, object_id, max(0.0, float(position_seconds)), now, stamp,
             str(device or "")[:60]),
        )

    def finish_listen_progress(self, user_id: str, object_id: str, now: int) -> None:
        self._run(
            "UPDATE listen_progress SET finished_at = COALESCE(finished_at, %s), "
            "dismissed_at = NULL WHERE user_id = %s AND object_id = %s",
            (int(now), user_id, object_id),
        )

    def restart_listen_progress(self, user_id: str, object_id: str, now: int) -> None:
        self._run(
            "UPDATE listen_progress SET position_seconds = 0, finished_at = NULL, "
            "dismissed_at = NULL, updated_at = %s WHERE user_id = %s AND object_id = %s",
            (int(now), user_id, object_id),
        )

    def dismiss_listen_progress(self, user_id: str, object_id: str, now: int) -> None:
        self._run(
            "UPDATE listen_progress SET dismissed_at = %s WHERE user_id = %s AND object_id = %s",
            (int(now), user_id, object_id),
        )

    def undismiss_listen_progress(self, user_id: str, object_id: str) -> None:
        self._run(
            "UPDATE listen_progress SET dismissed_at = NULL WHERE user_id = %s AND object_id = %s",
            (user_id, object_id),
        )

    def list_listen_goals(self, user_id: str) -> list:
        """Goal history, oldest week first, for streak evaluation (#443)."""
        return [dict(r) for r in self._all(
            "SELECT week_start, minutes FROM listen_goals WHERE user_id = %s "
            "ORDER BY week_start",
            (user_id,),
        )]

    def get_best_week_streak(self, user_id: str) -> int:
        row = self._one(
            "SELECT best_week_streak FROM users WHERE id = %s", (user_id,)
        )
        return int(row["best_week_streak"] or 0) if row else 0

    def bump_best_week_streak(self, user_id: str, weeks: int) -> None:
        self._run(
            "UPDATE users SET best_week_streak = GREATEST(COALESCE(best_week_streak, 0), %s) "
            "WHERE id = %s",
            (int(weeks), user_id),
        )

    def get_listen_goal(self, user_id: str, week_start: str) -> int | None:
        """Latest goal set for this week or any earlier week (#442)."""
        row = self._one(
            "SELECT minutes FROM listen_goals WHERE user_id = %s AND week_start <= %s "
            "ORDER BY week_start DESC LIMIT 1",
            (user_id, week_start),
        )
        return None if row is None else row["minutes"]

    def set_listen_goal(self, user_id: str, week_start: str, minutes: int | None, now: int) -> None:
        self._run(
            "INSERT INTO listen_goals (user_id, week_start, minutes, created_at) "
            "VALUES (%s, %s, %s, %s) ON CONFLICT(user_id, week_start) DO UPDATE SET "
            "minutes = excluded.minutes, created_at = excluded.created_at",
            (user_id, week_start, minutes, int(now)),
        )

    def unfinish_listen_progress(self, user_id: str, object_id: str) -> None:
        self._run(
            "UPDATE listen_progress SET finished_at = NULL WHERE user_id = %s AND object_id = %s",
            (user_id, object_id),
        )

    def revoke_sessions_beyond(
        self, max_expires_at: int, public_max_expires_at: int | None = None,
    ) -> int:
        """PostgreSQL twin of ``SqliteRepository.revoke_sessions_beyond``."""
        if public_max_expires_at is None:
            public_max_expires_at = max_expires_at
        return self._run(
            "DELETE FROM sessions WHERE "
            "(user_id IN (SELECT id FROM users WHERE COALESCE(role, '') = 'public') "
            " AND expires_at > %s) "
            "OR (user_id NOT IN (SELECT id FROM users WHERE COALESCE(role, '') = 'public') "
            " AND expires_at > %s)",
            (public_max_expires_at, max_expires_at),
        )

    def delete_session(self, sid: str) -> None:
        """Delete by stored row id (``session["id"]``, i.e. the digest)."""
        self._run("DELETE FROM sessions WHERE id = %s", (sid,))

    def extend_session(self, sid: str, expires_at: int) -> None:
        """Slide the session expiry forward. Only ever extends, never shortens."""
        self._run(
            "UPDATE sessions SET expires_at = %s WHERE id = %s AND expires_at < %s",
            (expires_at, sid, expires_at),
        )

    def set_session_master(self, sid: str, until: int | None) -> None:
        """Grant (epoch seconds) or end (None) master mode on one session."""
        self._run("UPDATE sessions SET master_until = %s WHERE id = %s", (until, sid))

    # -- applications / spaces / buckets (#35) ----------------------------
    def create_application(self, name: str) -> str:
        aid = self.new_id()
        self._run(
            "INSERT INTO applications (id, name, status, created_at) VALUES (%s, %s, 'active', %s)",
            (aid, name, self.now()),
        )
        return aid

    def get_application(self, aid: str) -> dict | None:
        return self._one(f"SELECT {APPLICATIONS_COLUMNS} FROM applications WHERE id = %s", (aid,))

    def get_application_by_name(self, name: str) -> dict | None:
        return self._one(f"SELECT {APPLICATIONS_COLUMNS} FROM applications WHERE name = %s", (name,))

    def list_applications(self) -> list:
        return self._all(f"SELECT {APPLICATIONS_COLUMNS} FROM applications ORDER BY created_at")

    def application_name_exists(self, name: str, exclude_id: str | None = None) -> bool:
        sql = "SELECT 1 AS x FROM applications WHERE name = %s"
        params: list = [name]
        if exclude_id is not None:
            sql += " AND id != %s"
            params.append(exclude_id)
        return self._one(sql, tuple(params)) is not None

    def update_application(
        self, aid: str, *, name: str | None = None, status: str | None = None
    ) -> None:
        sets: list[str] = []
        params: list = []
        if name is not None:
            sets.append("name = %s")
            params.append(name)
        if status is not None:
            sets.append("status = %s")
            params.append(status)
        if not sets:
            return
        params.append(aid)
        self._run(f"UPDATE applications SET {', '.join(sets)} WHERE id = %s", tuple(params))

    def count_spaces_for_application(self, aid: str) -> int:
        return int(self._one_required(
            "SELECT COUNT(*) AS n FROM spaces WHERE application_id = %s", (aid,)
        )["n"])

    def create_space(self, application_id: str, name: str, environment: str) -> str:
        sid = self.new_id()
        self._run(
            "INSERT INTO spaces (id, application_id, name, environment, status, "
            "created_at) VALUES (%s, %s, %s, %s, 'active', %s)",
            (sid, application_id, name, environment, self.now()),
        )
        return sid

    def get_space(self, sid: str) -> dict | None:
        return self._one(f"SELECT {SPACES_COLUMNS} FROM spaces WHERE id = %s", (sid,))

    def list_spaces(self, application_id: str | None = None) -> list:
        if application_id:
            return self._all(
                f"SELECT {SPACES_COLUMNS} FROM spaces WHERE application_id = %s ORDER BY created_at",
                (application_id,),
            )
        return self._all(f"SELECT {SPACES_COLUMNS} FROM spaces ORDER BY created_at")

    def space_exists(
        self, application_id: str, name: str, environment: str,
        exclude_id: str | None = None,
    ) -> bool:
        sql = (
            "SELECT 1 AS x FROM spaces WHERE application_id = %s AND name = %s "
            "AND environment = %s"
        )
        params: list = [application_id, name, environment]
        if exclude_id is not None:
            sql += " AND id != %s"
            params.append(exclude_id)
        return self._one(sql, tuple(params)) is not None

    def update_space(
        self, sid: str, *, name: str | None = None,
        environment: str | None = None, status: str | None = None,
    ) -> None:
        sets: list[str] = []
        params: list = []
        if name is not None:
            sets.append("name = %s")
            params.append(name)
        if environment is not None:
            sets.append("environment = %s")
            params.append(environment)
        if status is not None:
            sets.append("status = %s")
            params.append(status)
        if not sets:
            return
        params.append(sid)
        self._run(f"UPDATE spaces SET {', '.join(sets)} WHERE id = %s", tuple(params))

    def space_counts(self, sid: str) -> dict:
        def count(sql: str) -> int:
            return int(self._one_required(sql, (sid,))["n"])

        return {
            "buckets": count("SELECT COUNT(*) AS n FROM buckets WHERE space_id = %s"),
            "identities": count(
                "SELECT COUNT(*) AS n FROM service_identities WHERE space_id = %s"
            ),
            "objects": count("SELECT COUNT(*) AS n FROM objects WHERE space_id = %s"),
        }

    def create_bucket(self, space_id: str, name: str, is_default: bool = False) -> str:
        bid = self.new_id()
        self._run(
            "INSERT INTO buckets (id, space_id, name, is_default, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (bid, space_id, name, 1 if is_default else 0, self.now()),
        )
        return bid

    def get_bucket_for_space(self, space_id: str, name: str) -> dict | None:
        return self._one(
            f"SELECT {BUCKETS_COLUMNS} FROM buckets WHERE space_id = %s AND name = %s", (space_id, name)
        )

    def get_default_bucket(self, space_id: str) -> dict | None:
        # Strict default only (M06): see api/db.py.
        return self._one(
            f"SELECT {BUCKETS_COLUMNS} FROM buckets WHERE space_id = %s AND is_default = 1 "
            "ORDER BY created_at ASC LIMIT 1",
            (space_id,),
        )

    def get_bucket_by_name(self, name: str) -> dict | None:
        return self._one(f"SELECT {BUCKETS_COLUMNS} FROM buckets WHERE name = %s", (name,))

    def get_bucket(self, bid: str) -> dict | None:
        return self._one(f"SELECT {BUCKETS_COLUMNS} FROM buckets WHERE id = %s", (bid,))

    def list_buckets(self, space_id: str) -> list:
        return self._all(
            f"SELECT {BUCKETS_COLUMNS} FROM buckets WHERE space_id = %s ORDER BY created_at", (space_id,)
        )

    def has_object(self, bucket: str, object_key: str) -> bool:
        row = self._one(
            "SELECT 1 AS x FROM objects WHERE bucket = %s AND object_key = %s LIMIT 1",
            (bucket, object_key),
        )
        return row is not None

    def list_all_buckets(self) -> list:
        # Every registered bucket, oldest first; the API joins space/application
        # names so a bucket is never shown without its attachment (#M04).
        return self._all(f"SELECT {BUCKETS_COLUMNS} FROM buckets ORDER BY created_at, name")

    def set_default_bucket(self, space_id: str, bid: str, is_default: bool = True) -> None:
        # Exactly one default per space: clear the flag on the space's other
        # buckets, then set it on the target (scoped to the same space).
        if is_default:
            self._run("UPDATE buckets SET is_default = 0 WHERE space_id = %s", (space_id,))
            self._run(
                "UPDATE buckets SET is_default = 1 WHERE id = %s AND space_id = %s",
                (bid, space_id),
            )
        else:
            self._run(
                "UPDATE buckets SET is_default = 0 WHERE id = %s AND space_id = %s",
                (bid, space_id),
            )

    # -- service identities (#38) -----------------------------------------
    def create_identity(
        self, iid: str, application_id: str, space_id: str, name: str,
        secret_hash: str, scopes: str, expires_at: int | None = None,
    ) -> str:
        self._run(
            "INSERT INTO service_identities (id, application_id, space_id, name, "
            "secret_hash, scopes, created_at, expires_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (iid, application_id, space_id, name, secret_hash, scopes, self.now(), expires_at),
        )
        return iid

    def get_identity(self, iid: str) -> dict | None:
        return self._one(f"SELECT {SERVICE_IDENTITIES_COLUMNS} FROM service_identities WHERE id = %s", (iid,))

    def list_identities(self, space_id: str | None = None) -> list:
        if space_id:
            return self._all(
                f"SELECT {SERVICE_IDENTITIES_COLUMNS} FROM service_identities WHERE space_id = %s ORDER BY created_at",
                (space_id,),
            )
        return self._all(f"SELECT {SERVICE_IDENTITIES_COLUMNS} FROM service_identities ORDER BY created_at")

    def update_identity_secret(self, iid: str, secret_hash: str) -> None:
        self._run(
            "UPDATE service_identities SET secret_hash = %s, rotated_at = %s WHERE id = %s",
            (secret_hash, self.now(), iid),
        )

    # -- partner integrations -------------------------------------------
    _PARTNER_SELECT = (
        "SELECT p.*, i.name AS identity_name, i.scopes AS identity_scopes, "
        "i.expires_at AS identity_expires_at, i.last_used_at AS identity_last_used_at, "
        "i.revoked_at AS identity_revoked_at, i.rotated_at AS identity_rotated_at "
        "FROM partner_sites p JOIN service_identities i ON i.id = p.identity_id "
    )

    def create_partner_site(
        self, pid: str, space_id: str, identity_id: str, name: str, site_url: str,
        default_ttl_seconds: int | None, notes: str, created_by: str | None,
    ) -> str:
        now = self.now()
        self._run(
            "INSERT INTO partner_sites (id, space_id, identity_id, name, site_url, "
            "default_ttl_seconds, notes, created_by, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (pid, space_id, identity_id, name, site_url, default_ttl_seconds,
             notes, created_by, now, now),
        )
        return pid

    def list_partner_sites(self) -> list:
        return self._all(self._PARTNER_SELECT + "ORDER BY p.created_at")

    def get_partner_site(self, pid: str) -> dict | None:
        return self._one(self._PARTNER_SELECT + "WHERE p.id = %s", (pid,))

    def update_partner_site(
        self, pid: str, name: str, site_url: str,
        default_ttl_seconds: int | None, notes: str,
    ) -> None:
        self._run(
            "UPDATE partner_sites SET name = %s, site_url = %s, "
            "default_ttl_seconds = %s, notes = %s, updated_at = %s WHERE id = %s",
            (name, site_url, default_ttl_seconds, notes, self.now(), pid),
        )

    def delete_partner_site(self, pid: str) -> None:
        self._run("DELETE FROM partner_sites WHERE id = %s", (pid,))

    def revoke_identity(self, iid: str) -> None:
        self._run(
            "UPDATE service_identities SET revoked_at = %s WHERE id = %s",
            (self.now(), iid),
        )

    def touch_identity(self, iid: str, ts: int) -> None:
        self._run(
            "UPDATE service_identities SET last_used_at = %s WHERE id = %s", (ts, iid)
        )

    # -- object shares ----------------------------------------------------
    def create_share(
        self, object_id: str, space_id: str, created_by: str,
        created_by_kind: str, token_hash: str, expires_at: int,
        content_disposition: str = "attachment",
        max_uses: int | None = None,
    ) -> str:
        sid = self.new_id()
        self._run(
            "INSERT INTO object_shares (id, object_id, space_id, created_by, "
            "created_by_kind, token_hash, content_disposition, expires_at, "
            "max_uses, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (sid, object_id, space_id, created_by, created_by_kind, token_hash,
             content_disposition, expires_at, max_uses, self.now()),
        )
        return sid

    def get_share(self, sid: str) -> dict | None:
        return self._one(f"SELECT {OBJECT_SHARES_COLUMNS} FROM object_shares WHERE id = %s", (sid,))

    def get_share_by_token_hash(self, token_hash: str) -> dict | None:
        return self._one(
            f"SELECT {OBJECT_SHARES_COLUMNS} FROM object_shares WHERE token_hash = %s", (token_hash,)
        )

    def list_shares(self, object_id: str) -> list:
        return self._all(
            f"SELECT {OBJECT_SHARES_COLUMNS} FROM object_shares WHERE object_id = %s "
            "ORDER BY created_at DESC, id",
            (object_id,),
        )

    # -- content revisions (docs/CONTENT-REVISIONS.md, phase 1) ---------------
    # PostgreSQL twin of the SqliteRepository methods: identical signatures and
    # identical results. Persistence only — nothing calls these from the API yet.
    def create_revision(
        self, object_id: str, revision_number: int, bucket: str,
        storage_key: str, size_bytes: int, checksum_sha256: str,
        content_type: str, created_by_id: str | None = None,
        created_by_kind: str | None = None, keep_forever: bool = False,
    ) -> str:
        rid = self.new_id()
        self._run(
            "INSERT INTO object_revisions (id, object_id, revision_number, bucket, "
            "storage_key, size_bytes, checksum_sha256, content_type, created_at, "
            "created_by_id, created_by_kind, keep_forever) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (rid, object_id, revision_number, bucket, storage_key, size_bytes,
             checksum_sha256, content_type, self.now(), created_by_id,
             created_by_kind, 1 if keep_forever else 0),
        )
        return rid

    def list_revisions(self, object_id: str) -> list:
        return self._all(
            f"SELECT {OBJECT_REVISIONS_COLUMNS} FROM object_revisions WHERE object_id = %s "
            "ORDER BY revision_number DESC",
            (object_id,),
        )

    def count_object_keep_forever_revisions(self, object_id: str) -> int:
        row = self._one(
            "SELECT COUNT(*) AS n FROM object_revisions WHERE object_id = %s AND keep_forever = 1",
            (object_id,),
        )
        return int(row["n"]) if row else 0

    def delete_revisions_for_object(self, object_id: str) -> list[dict]:
        rows = self._all(
            "SELECT id, bucket, storage_key FROM object_revisions WHERE object_id = %s",
            (object_id,),
        )
        self._run("DELETE FROM object_revisions WHERE object_id = %s", (object_id,))
        return rows

    def get_revision(self, object_id: str, revision_id: str) -> dict | None:
        return self._one(
            f"SELECT {OBJECT_REVISIONS_COLUMNS} FROM object_revisions WHERE object_id = %s AND id = %s",
            (object_id, revision_id),
        )

    def delete_revision(self, revision_id: str) -> int:
        return self._run("DELETE FROM object_revisions WHERE id = %s", (revision_id,))

    def set_revision_keep_forever(self, revision_id: str, keep: bool) -> int:
        return self._run(
            "UPDATE object_revisions SET keep_forever = %s WHERE id = %s",
            (1 if keep else 0, revision_id),
        )

    def count_keep_forever(self, owner_id: str) -> int:
        """Revisions pinned by one owner, across all their objects (per-user cap)."""
        row = self._one(
            "SELECT COUNT(*) AS n FROM object_revisions r "
            "JOIN objects o ON o.id = r.object_id "
            "WHERE o.owner_id = %s AND r.keep_forever = 1",
            (owner_id,),
        )
        return int(row["n"]) if row else 0

    def consume_share(self, sid: str, now: int) -> bool:
        # See api/db.py: the guard is part of the UPDATE so a last use cannot be
        # redeemed twice by concurrent requests.
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE object_shares SET use_count = use_count + 1, "
                "last_used_at = %s WHERE id = %s AND revoked_at IS NULL "
                "AND expires_at > %s "
                "AND (max_uses IS NULL OR use_count < max_uses)",
                (now, sid, now),
            )
            return cur.rowcount == 1

    def revoke_share(self, sid: str, now: int) -> None:
        self._run(
            "UPDATE object_shares SET revoked_at = %s "
            "WHERE id = %s AND revoked_at IS NULL",
            (now, sid),
        )

    def delete_shares_for_object(self, object_id: str) -> None:
        self._run("DELETE FROM object_shares WHERE object_id = %s", (object_id,))

    # -- folder shares ----------------------------------------------------
    # PostgreSQL twin of the SqliteRepository methods, with identical signatures.
    def create_folder_share(
        self, folder_id: str, space_id: str, created_by: str,
        created_by_kind: str, token_hash: str, expires_at: int,
        max_uses: int | None = None,
    ) -> str:
        sid = self.new_id()
        self._run(
            "INSERT INTO folder_shares (id, folder_id, space_id, created_by, "
            "created_by_kind, token_hash, expires_at, max_uses, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (sid, folder_id, space_id, created_by, created_by_kind, token_hash,
             expires_at, max_uses, self.now()),
        )
        return sid

    def get_folder_share(self, sid: str) -> dict | None:
        return self._one(f"SELECT {FOLDER_SHARES_COLUMNS} FROM folder_shares WHERE id = %s", (sid,))

    def get_folder_share_by_token_hash(self, token_hash: str) -> dict | None:
        return self._one(
            f"SELECT {FOLDER_SHARES_COLUMNS} FROM folder_shares WHERE token_hash = %s", (token_hash,)
        )

    def list_folder_shares(self, folder_id: str) -> list:
        return self._all(
            f"SELECT {FOLDER_SHARES_COLUMNS} FROM folder_shares WHERE folder_id = %s "
            "ORDER BY created_at DESC, id",
            (folder_id,),
        )

    def consume_folder_share(self, sid: str, now: int) -> bool:
        with self._connection() as conn, conn.cursor() as cur:
            cur.execute(
                "UPDATE folder_shares SET use_count = use_count + 1, "
                "last_used_at = %s WHERE id = %s AND revoked_at IS NULL "
                "AND expires_at > %s "
                "AND (max_uses IS NULL OR use_count < max_uses)",
                (now, sid, now),
            )
            return cur.rowcount == 1

    def revoke_folder_share(self, sid: str, now: int) -> None:
        self._run(
            "UPDATE folder_shares SET revoked_at = %s "
            "WHERE id = %s AND revoked_at IS NULL",
            (now, sid),
        )

    # -- objects ----------------------------------------------------------
    def create_pending_object(
        self, *, space_id: str, application_id: str | None, environment: str | None,
        bucket: str, object_key: str, display_name: str, content_type: str,
        owner_id: str | None, actor_id: str, actor_kind: str,
        intent_expires_at: int | None, folder_id: str | None = None,
        expected_size_bytes: int | None = None,
        idempotency_key: str | None = None,
        content_encoding: str | None = None,
        transfer_session_id: str | None = None,
        replace_target_id: str | None = None,
    ) -> str:
        oid = self.new_id()
        now = self.now()
        self._run(
            """INSERT INTO objects (id, bucket, object_key, display_name, content_type,
               size_bytes, checksum_sha256, folder_id, owner_id, visibility, status,
               created_at, updated_at, actor_kind, actor_id, application_id, space_id,
               environment, intent_expires_at, expected_size_bytes, idempotency_key,
               content_encoding, transfer_session_id, replace_target_id)
               VALUES (%s, %s, %s, %s, %s, -1, '', %s, %s, 'private', 'pending', %s, %s,
                       %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)""",
            (oid, bucket, object_key, display_name, content_type, folder_id, owner_id,
             now, now, actor_kind, actor_id, application_id, space_id, environment,
             intent_expires_at, expected_size_bytes, idempotency_key, content_encoding,
             transfer_session_id, replace_target_id),
        )
        return oid

    def set_transfer_session(self, oid: str, transfer_session_id: str | None) -> None:
        """Attach a client session id to a live intent (replay without one)."""
        self._run(
            "UPDATE objects SET transfer_session_id = %s, updated_at = %s "
            "WHERE id = %s AND transfer_session_id IS NULL",
            (transfer_session_id, self.now(), oid),
        )

    # -- transfer history journal (#246) ----------------------------------
    def record_transfer_record(
        self, oid: str, status: str, *,
        final_size_bytes: int | None = None,
        checksum_sha256: str = "",
        failure_kind: str | None = None,
        error_message: str | None = None,
    ) -> str | None:
        """PostgreSQL twin of ``SqliteRepository.record_transfer_record``."""
        if status not in TRANSFER_RECORD_STATUSES:
            return None
        row = self._one(f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE id = %s", (oid,))
        if row is None:
            return None
        existing = self._one(
            "SELECT id FROM transfer_records WHERE object_id = %s", (oid,)
        )
        if existing is not None:
            return existing["id"]
        if final_size_bytes is None and status == "available":
            stored = row.get("size_bytes")
            if stored is not None and int(stored) >= 0:
                final_size_bytes = int(stored)
        if not checksum_sha256 and status == "available":
            checksum_sha256 = row.get("checksum_sha256") or ""
        rid = self.new_id()
        now = self.now()
        self._run(
            "INSERT INTO transfer_records (id, transfer_session_id, object_id, "
            "space_id, owner_id, actor_id, actor_kind, display_name, content_type, "
            "expected_size_bytes, final_size_bytes, status, failure_kind, "
            "error_message, checksum_sha256, created_at, terminal_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT DO NOTHING",
            (
                rid, row.get("transfer_session_id"), oid, row.get("space_id"),
                row.get("owner_id"), row.get("actor_id"), row.get("actor_kind"),
                row.get("display_name") or "", row.get("content_type") or "",
                row.get("expected_size_bytes"), final_size_bytes, status,
                failure_kind, sanitize_transfer_error(error_message),
                checksum_sha256 or "", int(row.get("created_at") or now), now,
            ),
        )
        return rid

    def list_transfer_records(
        self, *, space_id: str, owner_id: str | None = None,
        status: str | None = None,
        transfer_session_id: str | None = None,
        created_after: int | None = None,
        created_before: int | None = None,
        limit: int = 50, offset: int = 0,
    ):
        where, params = build_transfer_where(
            ph="%s", space_id=space_id, owner_id=owner_id, status=status,
            transfer_session_id=transfer_session_id,
            created_after=created_after, created_before=created_before,
        )
        params += [limit, offset]
        return self._all(
            f"SELECT {TRANSFER_RECORDS_COLUMNS} FROM transfer_records WHERE {where} "
            "ORDER BY terminal_at DESC, id ASC LIMIT %s OFFSET %s",
            tuple(params),
        )

    def get_transfer_record(
        self, rid: str, *, space_id: str, owner_id: str | None = None,
    ):
        sql = f"SELECT {TRANSFER_RECORDS_COLUMNS} FROM transfer_records WHERE id = %s AND space_id = %s"
        params = [rid, space_id]
        if owner_id is not None:
            sql += " AND owner_id = %s"
            params.append(owner_id)
        return self._one(sql, tuple(params))

    def purge_transfer_records_before(self, cutoff: int, limit: int = 500) -> int:
        """PostgreSQL twin of ``SqliteRepository.purge_transfer_records_before``."""
        return self._run(
            "DELETE FROM transfer_records WHERE id IN ("
            "SELECT id FROM transfer_records WHERE terminal_at < %s "
            "ORDER BY terminal_at ASC LIMIT %s)",
            (cutoff, limit),
        )

    def get_object_unscoped(self, oid: str) -> dict | None:
        """PostgreSQL twin of the unscoped lookup used by public progress."""
        return self._one(f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE id = %s", (oid,))

    def get_object(self, oid: str, *, space_id: str, owner_id: str | None = None):
        sql = f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE id = %s AND space_id = %s"
        params = [oid, space_id]
        if owner_id is not None:
            sql += " AND owner_id = %s"
            params.append(owner_id)
        return self._one(sql, tuple(params))

    def get_object_by_slug(self, slug: str):
        return self._one(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE public_slug = %s", (slug,)
        )

    def get_portal_settings(self) -> dict:
        rows = self._all("SELECT key, value FROM portal_settings")
        return {r["key"]: r["value"] for r in rows}

    def set_portal_setting(self, key: str, value: str | None, updated_by: str | None) -> None:
        import time
        self._run(
            "INSERT INTO portal_settings (key, value, updated_by, updated_at) "
            "VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value, "
            "updated_by = EXCLUDED.updated_by, updated_at = EXCLUDED.updated_at",
            (key, value, updated_by, int(time.time())),
        )

    def set_object_access(self, oid: str, access: str, premium_since: int | None = None) -> None:
        self._run(
            "UPDATE objects SET access = %s, premium_since = %s, "
            "version = version + 1, updated_at = %s WHERE id = %s",
            (access, premium_since, self.now(), oid),
        )

    def has_listen_progress(self, user_id: str, object_id: str) -> bool:
        row = self._one(
            "SELECT 1 FROM listen_progress WHERE user_id = %s AND object_id = %s",
            (user_id, object_id),
        )
        return row is not None

    def set_object_publication(
        self, oid: str, slug: str | None, published_at: int | None,
    ) -> None:
        self._run(
            "UPDATE objects SET public_slug = %s, published_at = %s, "
            "version = version + 1, updated_at = %s WHERE id = %s",
            (slug, published_at, self.now(), oid),
        )

    def set_object_thumbnail(
        self, oid: str, thumbnail_key: str | None,
        duration_seconds: float | None,
    ) -> None:
        self._run(
            "UPDATE objects SET thumbnail_key = %s, duration_seconds = %s WHERE id = %s",
            (thumbnail_key, duration_seconds, oid),
        )

    def set_object_cover(self, oid: str, cover_key: str | None) -> None:
        self._run("UPDATE objects SET cover_key = %s WHERE id = %s", (cover_key, oid))

    def set_object_emblematic(self, oid: str, emblematic: bool) -> None:
        """Curate real cover art for one book (0/1 for portability)."""
        self._run(
            "UPDATE objects SET emblematic_cover = %s WHERE id = %s",
            (int(bool(emblematic)), oid),
        )

    def set_object_duration(self, oid: str, duration_seconds: float) -> None:
        self._run(
            "UPDATE objects SET duration_seconds = %s WHERE id = %s",
            (float(duration_seconds), oid),
        )

    def mark_media_probe(self, oid: str, kind: str, now: int) -> None:
        column = {"cover": "cover_probe_at", "chapters": "chapters_probe_at"}[kind]
        self._run(f"UPDATE objects SET {column} = %s WHERE id = %s", (now, oid))

    def replace_audio_chapters(self, oid: str, chapters: list[dict]) -> None:
        with self._transaction():
            self._run("DELETE FROM audio_chapters WHERE object_id = %s", (oid,))
            self._run_many(
                "INSERT INTO audio_chapters "
                "(object_id, chapter_index, title, start_seconds, end_seconds) "
                "VALUES (%s, %s, %s, %s, %s)",
                [
                    (oid, int(c["index"]), str(c.get("title") or ""),
                     float(c["start"]), c.get("end"))
                    for c in chapters
                ],
            )

    def get_audio_chapters(self, oid: str) -> list:
        return self._all(
            "SELECT chapter_index, title, start_seconds, end_seconds "
            "FROM audio_chapters WHERE object_id = %s ORDER BY chapter_index",
            (oid,),
        )

    def get_audio_chapters_map(self, oids: list) -> dict:
        """Chapters of many objects in one query: ``{object_id: [chapter]}``."""
        result: dict = {oid: [] for oid in oids}
        if not oids:
            return result
        for row in self._all(
            "SELECT object_id, chapter_index, title, start_seconds, end_seconds "
            "FROM audio_chapters WHERE object_id = ANY(%s) "
            "ORDER BY object_id, chapter_index",
            (list(oids),),
        ):
            entry = dict(row)
            result[entry.pop("object_id")].append(entry)
        return result

    def replace_object_content(self, target_id: str, source_id: str, source: dict) -> None:
        with self._transaction():
            self._run("DELETE FROM objects WHERE id = %s", (source_id,))
            self._run(
                "UPDATE objects SET bucket = %s, object_key = %s, size_bytes = %s, "
                "checksum_sha256 = %s, content_type = %s, expected_size_bytes = %s, "
                "content_encoding = %s, thumbnail_key = %s, duration_seconds = %s, "
                "scrubbed_at = %s, scrub_result = 'ok', version = version + 1, "
                "updated_at = %s WHERE id = %s",
                (source["bucket"], source["object_key"], source["size_bytes"],
                 source["checksum_sha256"], source["content_type"],
                 source.get("expected_size_bytes"), source.get("content_encoding"),
                 source.get("thumbnail_key"), source.get("duration_seconds"),
                 self.now(), self.now(), target_id),
            )

    def list_objects(
        self, *, space_id: str, owner_id: str | None = None,
        folder_id: str | None = None, q: str | None = None,
        search: str | None = None,
        status: str | None = None, hide_deleted: bool = False,
        content_type: str | None = None, tag: str | None = None,
        tags: list[str] | None = None, tag_mode: str = "all",
        min_size: int | None = None, max_size: int | None = None,
        created_after: int | None = None, created_before: int | None = None,
        sort: str = "created_at", order: str = "desc",
        limit: int = 50, offset: int = 0,
    ):
        # Filters and sort are built by api/object_query.py so this stays in
        # lockstep with the SQLite repository (M02).
        where, params = build_object_where(
            ph="%s", space_id=space_id, owner_id=owner_id, folder_id=folder_id,
            q=q, search=search,
            status=status, hide_deleted=hide_deleted,
            content_type=content_type, tag=tag, tags=tags, tag_mode=tag_mode,
            min_size=min_size,
            max_size=max_size, created_after=created_after,
            created_before=created_before,
        )
        sql = (
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE {where} "
            f"{order_clause(sort=sort, order=order)} LIMIT %s OFFSET %s"
        )
        params += [limit, offset]
        return self._all(sql, tuple(params))

    def count_pending(
        self, *, space_id: str, owner_id: str | None = None,
        min_expires_at: int | None = None,
    ) -> int:
        sql = "SELECT COUNT(*) AS n FROM objects WHERE status = 'pending' AND space_id = %s"
        params: list = [space_id]
        if owner_id is not None:
            sql += " AND owner_id = %s"
            params.append(owner_id)
        if min_expires_at is not None:
            # Expired intents stay 'pending' until the sweep deletes their
            # bytes: they must not count against the live-intent cap.
            sql += " AND (intent_expires_at IS NULL OR intent_expires_at >= %s)"
            params.append(min_expires_at)
        row = self._one_required(sql, tuple(params))
        return int(row["n"])

    def reserved_bytes_for(self, *, space_id: str,
                           owner_id: str | None = None,
                           min_expires_at: int | None = None) -> int:
        """PostgreSQL twin of ``SqliteRepository.reserved_bytes_for``."""
        sql = (
            "SELECT COALESCE(SUM(expected_size_bytes), 0) AS n FROM objects "
            "WHERE status = 'pending' AND space_id = %s"
        )
        params: list = [space_id]
        if owner_id is not None:
            sql += " AND owner_id = %s"
            params.append(owner_id)
        else:
            sql += " AND owner_id IS NULL"
        if min_expires_at is not None:
            sql += " AND (intent_expires_at IS NULL OR intent_expires_at >= %s)"
            params.append(min_expires_at)
        row = self._one_required(sql, tuple(params))
        return int(row["n"])

    def get_pending_by_idempotency(
        self, *, actor_id: str, idempotency_key: str, space_id: str,
    ):
        """The live pending intent for an ``Idempotency-Key`` + actor, if any."""
        return self._one(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE status = 'pending' AND actor_id = %s "
            "AND idempotency_key = %s AND space_id = %s ORDER BY created_at DESC LIMIT 1",
            (actor_id, idempotency_key, space_id),
        )

    # -- asynchronous verification (N5) ------------------------------------
    def mark_verifying(self, oid: str, etag: str | None) -> None:
        """Hand an uploaded object to the verification worker."""
        self._run(
            "UPDATE objects SET status = 'verifying', verify_etag = %s, "
            "verify_lease_until = NULL, verify_attempts = 0, updated_at = %s "
            "WHERE id = %s AND status IN ('pending', 'verifying')",
            (etag, self.now(), oid),
        )

    def claim_verification(self, now: int, lease_until: int):
        """Take the oldest verifying object nobody holds, under a lease.

        ``FOR UPDATE SKIP LOCKED`` lets several workers claim in parallel
        without blocking or taking the same row; a crashed worker's lease
        simply runs out and the object is taken again.
        """
        return self._one(
            "UPDATE objects SET verify_lease_until = %s, "
            "verify_attempts = COALESCE(verify_attempts, 0) + 1 "
            "WHERE id = (SELECT id FROM objects WHERE status = 'verifying' "
            "AND (verify_lease_until IS NULL OR verify_lease_until < %s) "
            "ORDER BY updated_at ASC LIMIT 1 FOR UPDATE SKIP LOCKED) "
            f"RETURNING {OBJECTS_COLUMNS}",
            (lease_until, now),
        )

    def extend_verification(self, oid: str, lease_until: int) -> None:
        """Push the lease (heartbeat while hashing, or a retry delay)."""
        self._run(
            "UPDATE objects SET verify_lease_until = %s WHERE id = %s AND status = 'verifying'",
            (lease_until, oid),
        )

    def get_by_idempotency(
        self, *, actor_id: str, idempotency_key: str, space_id: str,
    ):
        """Newest object of any status for an ``Idempotency-Key`` + actor."""
        return self._one(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE actor_id = %s AND idempotency_key = %s "
            "AND space_id = %s ORDER BY created_at DESC LIMIT 1",
            (actor_id, idempotency_key, space_id),
        )

    def storage_commitment(self) -> dict:
        """Bytes the object store holds or has promised, across every space.

        ``stored``: verified bytes still on disk (available, trash, purge in
        progress). ``reserved``: declared sizes of uploads not yet verified
        (pending, verifying) — counted from the moment the intent is issued.
        """
        row = self._one_required(
            "SELECT "
            "COALESCE(SUM(CASE WHEN status IN ('available', 'deleted', 'purging') "
            "AND size_bytes > 0 THEN size_bytes ELSE 0 END), 0) AS stored, "
            "COALESCE(SUM(CASE WHEN status IN ('pending', 'verifying') "
            "AND expected_size_bytes > 0 THEN expected_size_bytes ELSE 0 END), 0) AS reserved "
            "FROM objects"
        )
        return {"stored": int(row["stored"]), "reserved": int(row["reserved"])}
    # -- periodic integrity scrub ------------------------------------------
    def has_pending_uploads(self, since: int) -> bool:
        """True if an upload intent created at or after ``since`` is still pending."""
        return self._one(
            "SELECT 1 AS n FROM objects WHERE status = 'pending' AND created_at >= %s LIMIT 1",
            (since,),
        ) is not None

    def has_verifying_before(self, cutoff: int) -> bool:
        """True if an object has been waiting for verification since ``cutoff``."""
        return self._one(
            "SELECT 1 AS n FROM objects WHERE status = 'verifying' AND updated_at <= %s LIMIT 1",
            (cutoff,),
        ) is not None

    def claim_scrub(self, now: int, lease_until: int, checked_before: int):
        """Take the available object checked longest ago (never-checked first),
        under a lease, if it is due (checked before ``checked_before``)."""
        return self._one(
            "UPDATE objects SET scrub_lease_until = %s WHERE id = ("
            "SELECT id FROM objects WHERE status = 'available' "
            "AND (scrubbed_at IS NULL OR scrubbed_at < %s) "
            "AND (scrub_lease_until IS NULL OR scrub_lease_until < %s) "
            "ORDER BY COALESCE(scrubbed_at, 0) ASC, created_at ASC LIMIT 1 "
            f"FOR UPDATE SKIP LOCKED) RETURNING {OBJECTS_COLUMNS}",
            (lease_until, checked_before, now),
        )

    def record_scrub(self, oid: str, result: str, at: int) -> None:
        self._run(
            "UPDATE objects SET scrubbed_at = %s, scrub_result = %s, scrub_lease_until = NULL "
            "WHERE id = %s",
            (at, result, oid),
        )

    def has_active_transfers(self, since: int) -> bool:
        """True while uploads are in flight: a verifying object, or a pending
        intent created at or after ``since``. The scrubber yields to them."""
        return self._one(
            "SELECT 1 AS n FROM objects WHERE status = 'verifying' "
            "OR (status = 'pending' AND created_at >= %s) LIMIT 1",
            (since,),
        ) is not None

    def release_scrub(self, oid: str) -> None:
        """Give the object back unchecked (storage outage): retried next run."""
        self._run("UPDATE objects SET scrub_lease_until = NULL WHERE id = %s", (oid,))

    def integrity_summary(self) -> dict:
        rows = self._all(
            "SELECT COALESCE(scrub_result, 'unchecked') AS result, COUNT(*) AS n, "
            "MIN(scrubbed_at) AS oldest FROM objects WHERE status IN ('available', 'suspect') "
            "GROUP BY COALESCE(scrub_result, 'unchecked')"
        )
        return {r["result"]: {"count": int(r["n"]), "oldest": r["oldest"]} for r in rows}

    def list_integrity_problems(self, limit: int = 100):
        return self._all(
            "SELECT id, space_id, display_name, size_bytes, scrub_result, scrubbed_at "
            "FROM objects WHERE status IN ('available', 'suspect') "
            "AND scrub_result IN ('mismatch', 'missing') "
            "ORDER BY scrubbed_at DESC LIMIT %s",
            (limit,),
        )
    def object_states_for_keys(self, bucket: str, keys: list) -> dict:
        """Catalogue state of storage keys: ``{key: {id, status, multipart_upload_id}}``.

        Keys without a row are absent from the result (storage orphans).
        """
        out: dict = {}
        if not keys:
            return out
        for r in self._all(
            "SELECT id, object_key, status, multipart_upload_id FROM objects "
            "WHERE bucket = %s AND object_key = ANY(%s)",
            (bucket, list(keys)),
        ):
            out[r["object_key"]] = {
                "id": r["id"], "status": r["status"],
                "multipart_upload_id": r["multipart_upload_id"],
            }
        return out

    def revision_keys(self, bucket: str, keys: list) -> set[str]:
        """Storage keys that belong to unpurged content revisions.

        These bytes are accounted for by ``object_revisions`` and must never be
        treated as storage orphans, even though no live object row owns them.
        """
        if not keys:
            return set()
        rows = self._all(
            "SELECT storage_key FROM object_revisions "
            "WHERE bucket = %s AND purged_at IS NULL AND storage_key = ANY(%s)",
            (bucket, list(keys)),
        )
        return {r["storage_key"] for r in rows}

    def has_revision_key(self, bucket: str, key: str) -> bool:
        row = self._one(
            "SELECT 1 AS n FROM object_revisions WHERE bucket = %s AND storage_key = %s "
            "AND purged_at IS NULL LIMIT 1",
            (bucket, key),
        )
        return row is not None

    TERMINAL_STATUSES = {"failed", "expired", "aborted", "deleted"}

    def mark_available(self, oid: str, size_bytes: int, checksum_sha256: str,
                       expected_version=None) -> int:
        if expected_version is None:
            n = self._run(
                "UPDATE objects SET status = 'available', size_bytes = %s, "
                "checksum_sha256 = %s, version = version + 1, updated_at = %s, "
                "scrubbed_at = %s, scrub_result = 'ok' "
                "WHERE id = %s AND status IN ('pending', 'verifying')",
                (size_bytes, checksum_sha256, self.now(), self.now(), oid),
            )
        else:
            n = self._run(
                "UPDATE objects SET status = 'available', size_bytes = %s, "
                "checksum_sha256 = %s, version = version + 1, updated_at = %s, "
                "scrubbed_at = %s, scrub_result = 'ok' "
                "WHERE id = %s AND status IN ('pending', 'verifying') AND version = %s",
                (size_bytes, checksum_sha256, self.now(), self.now(), oid, expected_version),
            )
        if n:
            with suppress(Exception):
                self.record_transfer_record(
                    oid, "available", final_size_bytes=size_bytes,
                    checksum_sha256=checksum_sha256,
                )
        return n

    def set_multipart(self, oid: str, upload_id: str | None,
                      part_bytes: int | None) -> None:
        """Record (or clear, with ``upload_id=None``) a multipart session (#72)."""
        self._run(
            "UPDATE objects SET multipart_upload_id = %s, multipart_part_bytes = %s, "
            "updated_at = %s WHERE id = %s",
            (upload_id, part_bytes, self.now(), oid),
        )

    def list_pending_before(self, cutoff: int, limit: int = 500,
                            multipart_expired_before: int | None = None):
        # A multipart session lives longer than a single-PUT intent: it is only
        # stale once its own expiry has passed, whatever its creation time.
        mp_cut = multipart_expired_before if multipart_expired_before is not None else cutoff
        return self._all(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE status = 'pending' AND created_at < %s "
            "AND (multipart_upload_id IS NULL OR intent_expires_at < %s) "
            "ORDER BY created_at ASC LIMIT %s",
            (cutoff, mp_cut, limit),
        )

    def list_available(self, limit: int = 500):
        """Available rows oldest-first, bounded (M07 orphan scan)."""
        return self._all(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE status = 'available' "
            "ORDER BY updated_at ASC LIMIT %s",
            (limit,),
        )

    def mark_reverified(self, oid: str, size_bytes: int,
                        checksum_sha256: str) -> int:
        """PostgreSQL twin of ``SqliteRepository.mark_reverified``."""
        return self._run(
            "UPDATE objects SET status = 'available', size_bytes = %s, "
            "checksum_sha256 = %s, version = version + 1, updated_at = %s, "
            "scrubbed_at = %s, scrub_result = 'ok' "
            "WHERE id = %s AND status IN ('available', 'suspect', 'failed')",
            (size_bytes, checksum_sha256, self.now(), self.now(), oid),
        )

    def set_status(self, oid: str, status: str, *,
                   expected_version=None, allowed_from=None,
                   failure_kind: str | None = None,
                   error_message: str | None = None) -> int:
        clauses = ["status = %s", "version = version + 1", "updated_at = %s"]
        params = [status, self.now()]
        where = ["id = %s"]
        params2 = [oid]
        if allowed_from:
            where.append(f"status IN ({','.join(['%s'] * len(allowed_from))})")
            params2.extend(allowed_from)
        if expected_version is not None:
            where.append("version = %s")
            params2.append(expected_version)
        if status in self.TERMINAL_STATUSES:
            clauses.append("terminal_since = COALESCE(terminal_since, %s)")
            params.insert(1, self.now())
        sql = "UPDATE objects SET " + ", ".join(clauses) + " WHERE " + " AND ".join(where)
        n = self._run(sql, tuple(params + params2))
        if n and status in TRANSFER_RECORD_STATUSES and status != "available":
            with suppress(Exception):
                self.record_transfer_record(
                    oid, status, failure_kind=failure_kind,
                    error_message=error_message,
                )
        return n

    def list_status_before(self, status: str, cutoff: int, limit: int = 500):
        """Rows in ``status`` not updated since ``cutoff``, oldest first."""
        return self._all(
            f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE status = %s AND updated_at < %s "
            "ORDER BY updated_at ASC LIMIT %s",
            (status, cutoff, limit),
        )

    def delete_object_row(self, oid: str) -> None:
        self._run("DELETE FROM media_renditions WHERE object_id = %s", (oid,))
        self._run("DELETE FROM objects WHERE id = %s", (oid,))

    # -- folders (#61) ----------------------------------------------------
    # Folders are logical catalogue entities owned by a human user. They are
    # never real host directories; parent/child links live in `parent_id`.
    def create_folder(self, owner_id: str, name: str, parent_id: str | None = None) -> str:
        fid = self.new_id()
        self._run(
            "INSERT INTO folders (id, owner_id, parent_id, name, created_at) "
            "VALUES (%s, %s, %s, %s, %s)",
            (fid, owner_id, parent_id, name, self.now()),
        )
        return fid

    def get_folder(self, fid: str, *, owner_id: str) -> dict | None:
        return self._one(
            f"SELECT {FOLDERS_COLUMNS} FROM folders WHERE id = %s AND owner_id = %s", (fid, owner_id)
        )

    def get_folder_size(self, *, folder_id: str, owner_id: str) -> int:
        """Taille totale (octets) d'un dossier : objets disponibles directement
        + taille récursive des sous-dossiers (CTE récursive)."""
        row = self._one_required(
            """
            WITH RECURSIVE folder_tree AS (
                SELECT id FROM folders WHERE id = %s AND owner_id = %s
                UNION ALL
                SELECT f.id FROM folders f
                JOIN folder_tree ft ON f.parent_id = ft.id
                WHERE f.owner_id = %s
            )
            SELECT COALESCE(SUM(o.size_bytes), 0) AS n
            FROM objects o
            JOIN folder_tree ft ON o.folder_id = ft.id
            WHERE o.owner_id = %s AND o.status = 'available'
            """,
            (folder_id, owner_id, owner_id, owner_id),
        )
        return int(row["n"] or 0)

    def list_folders(self, *, owner_id: str, parent_id: str | None = None) -> list:
        # parent_id=None lists the root level (parent_id IS NULL).
        if parent_id is None:
            return self._all(
                f"SELECT {FOLDERS_COLUMNS} FROM folders WHERE owner_id = %s AND parent_id IS NULL "
                'ORDER BY name COLLATE "C"',
                (owner_id,),
            )
        return self._all(
            f"SELECT {FOLDERS_COLUMNS} FROM folders WHERE owner_id = %s AND parent_id = %s "
            'ORDER BY name COLLATE "C"',
            (owner_id, parent_id),
        )

    def list_all_folders(self, *, owner_id: str) -> list:
        # Flat listing of the owner's whole tree in one query (#62 follow-up).
        # Ordered by name for a deterministic payload; the client rebuilds the
        # hierarchy from parent_id. Owner-scoped, so no cross-user leak.
        # COLLATE "C": byte order, same as SQLite, whatever the database locale
        # (an en_US.utf8 cluster would put "d10-x" before "d1-x").
        return self._all(
            f'SELECT {FOLDERS_COLUMNS} FROM folders WHERE owner_id = %s ORDER BY name COLLATE "C", id',
            (owner_id,),
        )

    def folder_name_exists(
        self, *, owner_id: str, parent_id: str | None, name: str,
        exclude_id: str | None = None,
    ) -> bool:
        if parent_id is None:
            sql = "SELECT 1 AS x FROM folders WHERE owner_id = %s AND parent_id IS NULL AND name = %s"
            params: list = [owner_id, name]
        else:
            sql = "SELECT 1 AS x FROM folders WHERE owner_id = %s AND parent_id = %s AND name = %s"
            params = [owner_id, parent_id, name]
        if exclude_id is not None:
            sql += " AND id != %s"
            params.append(exclude_id)
        return self._one(sql, tuple(params)) is not None

    def rename_folder(self, fid: str, *, owner_id: str, name: str) -> None:
        self._run(
            "UPDATE folders SET name = %s WHERE id = %s AND owner_id = %s", (name, fid, owner_id)
        )

    def set_folder_parent(
        self, fid: str, *, owner_id: str, parent_id: str | None
    ) -> None:
        self._run(
            "UPDATE folders SET parent_id = %s WHERE id = %s AND owner_id = %s",
            (parent_id, fid, owner_id),
        )

    def set_object_folder(self, oid: str, *, folder_id: str | None) -> None:
        # File an object into a folder, or unfiled (folder_id IS NULL). Scope is
        # enforced by the caller first (#61/#62): the route reads the object with
        # the caller's space/owner filter before issuing this update.
        self._run(
            "UPDATE objects SET folder_id = %s, updated_at = %s WHERE id = %s",
            (folder_id, self.now(), oid),
        )

    def folder_child_count(self, fid: str, *, owner_id: str) -> int:
        return int(self._one_required(
            "SELECT COUNT(*) AS n FROM folders WHERE parent_id = %s AND owner_id = %s",
            (fid, owner_id),
        )["n"])

    def folder_object_count(self, fid: str, *, owner_id: str) -> int:
        # Only live objects keep a folder "non-empty". Live means an object the
        # user can still act on: committed (``available``) plus in-flight
        # uploads (``pending``/``verifying``), which must block the delete
        # because their bytes may still land in the folder. Every other status
        # (deleted, failed, expired, aborted, purging) is a leftover row hidden
        # from the listings (api/object_query.py) but still carrying a
        # ``folder_id``: counting it would refuse the DELETE of a folder the
        # user already sees as empty, forever.
        return int(self._one_required(
            "SELECT COUNT(*) AS n FROM objects WHERE folder_id = %s AND owner_id = %s "
            "AND status IN ('available', 'pending', 'verifying')",
            (fid, owner_id),
        )["n"])

    def release_folder_objects(self, fid: str, *, owner_id: str) -> None:
        # Called just before the folder row is deleted, after the counts
        # confirmed no live object remains attached. Detach every leftover row
        # (a dangling ``objects.folder_id`` would break the FK on PostgreSQL)
        # and mark it ``deleted`` so failed/aborted/expired leftovers do not
        # reappear as unfiled rows in the root listing. The guard keeps the
        # live statuses out even if a caller skipped the count check; rows are
        # kept in the catalogue until an explicit purge.
        self._run(
            "UPDATE objects SET folder_id = NULL, status = 'deleted', updated_at = %s "
            "WHERE folder_id = %s AND owner_id = %s "
            "AND status NOT IN ('available', 'pending', 'verifying')",
            (self.now(), fid, owner_id),
        )

    def delete_folder(self, fid: str, *, owner_id: str) -> None:
        self._run("DELETE FROM folders WHERE id = %s AND owner_id = %s", (fid, owner_id))

    # -- observability (#40, M07) ----------------------------------------
    def ping(self) -> None:
        """Liveness probe for supervision: raises on any backend failure."""
        self._one("SELECT 1")

    def stored_bytes(self) -> int:
        """Verified bytes currently held: available objects only (M07)."""
        row = self._one_required(
            "SELECT COALESCE(SUM(size_bytes), 0) AS n FROM objects "
            "WHERE status = 'available'"
        )
        return int(row["n"])

    def space_usage(self, sid: str) -> dict:
        """Real per-space consumption for the M07 usage endpoint."""
        by_status = {
            row["status"]: row["n"]
            for row in self._all(
                "SELECT status, COUNT(*) AS n FROM objects "
                "WHERE space_id = %s GROUP BY status", (sid,)
            )
        }
        row = self._one_required(
            "SELECT COUNT(*) AS n, COALESCE(SUM(size_bytes), 0) AS bytes "
            "FROM objects WHERE space_id = %s AND status = 'available'",
            (sid,),
        )
        pending = int(self._one_required(
            "SELECT COUNT(*) AS n FROM objects "
            "WHERE space_id = %s AND status = 'pending'", (sid,),
        )["n"])
        return {
            "objects_by_status": by_status,
            "available_count": int(row["n"]),
            "stored_bytes": int(row["bytes"]),
            "pending_count": pending,
        }

    def get_space_quotas(self, sid: str) -> dict | None:
        return self._one(f"SELECT {SPACE_QUOTAS_COLUMNS} FROM space_quotas WHERE space_id = %s", (sid,))

    def set_space_quotas(
        self, sid: str, storage_bytes: int | None,
        egress_bytes_monthly: int | None, updated_by: str | None,
    ) -> None:
        self._run(
            "INSERT INTO space_quotas (space_id, storage_bytes, "
            "egress_bytes_monthly, updated_at, updated_by) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (space_id) DO UPDATE SET "
            "storage_bytes = excluded.storage_bytes, "
            "egress_bytes_monthly = excluded.egress_bytes_monthly, "
            "updated_at = excluded.updated_at, updated_by = excluded.updated_by",
            (sid, storage_bytes, egress_bytes_monthly, self.now(), updated_by),
        )

    def get_space_usage_monthly(self, sid: str, period: str) -> dict | None:
        return self._one(
            f"SELECT {SPACE_USAGE_MONTHLY_COLUMNS} FROM space_usage_monthly WHERE space_id = %s AND period = %s",
            (sid, period),
        )

    def record_space_egress(
        self, sid: str, period: str, kind: str, size_bytes: int,
    ) -> None:
        column = {
            "download": "download_intents",
            "preview": "preview_intents",
            "share": "share_redemptions",
        }[kind]
        self._run(
            "INSERT INTO space_usage_monthly (space_id, period, egress_bytes, "
            f"{column}, updated_at) VALUES (%s, %s, %s, 1, %s) "
            "ON CONFLICT (space_id, period) DO UPDATE SET "
            "egress_bytes = space_usage_monthly.egress_bytes + excluded.egress_bytes, "
            f"{column} = space_usage_monthly.{column} + 1, "
            "updated_at = excluded.updated_at",
            (sid, period, max(0, int(size_bytes)), self.now()),
        )


    # -- tags and packs (Sprint 2) --------------------------------------
    def set_object_tags(self, oid: str, tags: list) -> None:
        self._run("DELETE FROM object_tags WHERE object_id = %s", (oid,))
        self._run_many(
            "INSERT INTO object_tags (object_id, tag) VALUES (%s, %s)",
            [(oid, tag) for tag in tags],
        )

    def get_object_tags(self, oid: str) -> list:
        return [r["tag"] for r in self._all(
            "SELECT tag FROM object_tags WHERE object_id = %s ORDER BY tag", (oid,)
        )]

    def list_tags_for_objects(self, ids: list) -> dict:
        if not ids:
            return {}
        marks = ",".join("%s" for _ in ids)
        rows = self._all(
            f"SELECT object_id, tag FROM object_tags WHERE object_id IN ({marks}) "
            "ORDER BY tag", tuple(ids),
        )
        out: dict = {}
        for row in rows:
            out.setdefault(row["object_id"], []).append(row["tag"])
        return out

    def list_tag_counts(
        self, *, space_id: str, owner_id: str | None = None,
        limit: int = 200,
    ) -> list:
        """PostgreSQL twin of Repository.list_tag_counts (same visibility)."""
        where, params = build_object_where(
            ph="%s", space_id=space_id, owner_id=owner_id, hide_deleted=True,
        )
        sql = (
            "SELECT t.tag AS tag, COUNT(*) AS n FROM object_tags t "
            "JOIN objects ON objects.id = t.object_id "
            f"WHERE {where} GROUP BY t.tag ORDER BY n DESC, t.tag ASC LIMIT %s"
        )
        return self._all(sql, tuple(params) + (limit,))

    # -- Shared public rate limits and revocable media grants ---------------
    def rate_hit(self, key: str, *, now: float, window: float, limit: int) -> tuple[bool, int]:
        """PostgreSQL twin: atomic counter shared by every API worker."""
        self._run(
            "INSERT INTO public_rate_counters(key, window_start, hits) VALUES(%s,%s,1) "
            "ON CONFLICT(key) DO UPDATE SET "
            "window_start = CASE WHEN public_rate_counters.window_start < %s "
            "THEN excluded.window_start ELSE public_rate_counters.window_start END, "
            "hits = CASE WHEN public_rate_counters.window_start < %s THEN 1 "
            "ELSE LEAST(public_rate_counters.hits + 1, %s) END",
            (key, now, now - window, now - window, limit + 1),
        )
        row = self._one(
            "SELECT window_start, hits FROM public_rate_counters WHERE key = %s", (key,)
        )
        if row is None or int(row["hits"]) <= limit:
            return True, 0
        retry = max(1, int(window - (now - float(row["window_start"]))))
        return False, retry

    def rate_peek(self, key: str, *, now: float, window: float, limit: int) -> tuple[bool, int]:
        """Read-only check: has ``key`` exhausted ``limit`` in the current window?"""
        row = self._one(
            "SELECT window_start, hits FROM public_rate_counters WHERE key = %s", (key,)
        )
        if row is None:
            return True, 0
        window_start = float(row["window_start"])
        if now - window_start >= window:
            return True, 0
        if int(row["hits"]) < limit:
            return True, 0
        retry = max(1, int(window - (now - window_start)))
        return False, retry

    def rate_clear(self, key: str) -> None:
        """Reset one counter (e.g. after a successful authentication)."""
        self._run("DELETE FROM public_rate_counters WHERE key = %s", (key,))

    def clear_rate_counters(self) -> None:
        self._run("DELETE FROM public_rate_counters")

    def create_public_access_grant(
        self, token_hash: str, oid: str, space_id: str, actor_id: str,
        created_at: int, expires_at: int,
    ) -> None:
        self._run(
            "INSERT INTO public_access_grants"
            "(token_hash, object_id, space_id, actor_id, created_at, expires_at) "
            "VALUES(%s,%s,%s,%s,%s,%s)",
            (token_hash, oid, space_id, actor_id, created_at, expires_at),
        )

    def get_public_access_grant(self, token_hash: str):
        return self._one(
            f"SELECT {PUBLIC_ACCESS_GRANTS_COLUMNS} FROM public_access_grants WHERE token_hash = %s", (token_hash,)
        )

    def revoke_public_access_grant(self, token_hash: str, at: int) -> int:
        return self._run(
            "UPDATE public_access_grants SET revoked_at = %s "
            "WHERE token_hash = %s AND revoked_at IS NULL",
            (at, token_hash),
        )

    def revoke_public_access_grants_for_object(self, oid: str, at: int) -> int:
        return self._run(
            "UPDATE public_access_grants SET revoked_at = %s "
            "WHERE object_id = %s AND revoked_at IS NULL",
            (at, oid),
        )

    def purge_expired_public_access_grants(self, now: int) -> int:
        return self._run(
            "DELETE FROM public_access_grants WHERE expires_at < %s", (now,)
        )

    def create_collection(
        self, cid: str, space_id: str, owner_id, slug: str,
        title: str, description: str,
    ) -> str:
        now = self.now()
        self._run(
            "INSERT INTO collections (id, space_id, owner_id, slug, title, "
            "description, created_at, updated_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
            (cid, space_id, owner_id, slug, title, description, now, now),
        )
        return cid

    def list_collections(self, space_id: str, owner_id=None) -> list:
        sql = (
            "SELECT c.*, (SELECT COUNT(*) FROM collection_items i "
            "WHERE i.collection_id = c.id) AS item_count "
            "FROM collections c WHERE c.space_id = %s"
        )
        params = [space_id]
        if owner_id is not None:
            sql += " AND c.owner_id = %s"
            params.append(owner_id)
        sql += " ORDER BY c.created_at DESC"
        return self._all(sql, tuple(params))

    def get_published_collections_for_object(self, oid: str) -> list:
        """PostgreSQL twin: published packs containing one object."""
        return self._all(
            "SELECT c.* FROM collections c JOIN collection_items i "
            "ON i.collection_id = c.id WHERE i.object_id = %s "
            "AND c.published_at IS NOT NULL ORDER BY c.updated_at DESC",
            (oid,),
        )

    def list_published_collections(self) -> list:
        """Published collections for the public portal, newest first.

        Deliberately not scoped to a space: publication is an explicit act and
        the portal must show every pack the operators chose to publish.
        """
        return self._all(
            "SELECT c.*, (SELECT COUNT(*) FROM collection_items i "
            "WHERE i.collection_id = c.id) AS item_count "
            "FROM collections c WHERE c.published_at IS NOT NULL "
            "ORDER BY c.updated_at DESC"
        )

    def get_collection(self, cid: str):
        return self._one(f"SELECT {COLLECTIONS_COLUMNS} FROM collections WHERE id = %s", (cid,))

    def get_collection_by_slug(self, slug: str):
        return self._one(f"SELECT {COLLECTIONS_COLUMNS} FROM collections WHERE slug = %s", (slug,))

    def update_collection(self, cid: str, title: str, description: str, published_at) -> None:
        self._run(
            "UPDATE collections SET title = %s, description = %s, published_at = %s, "
            "updated_at = %s WHERE id = %s",
            (title, description, published_at, self.now(), cid),
        )

    def replace_collection_items(self, cid: str, object_ids: list) -> None:
        with self._transaction():
            self._run("DELETE FROM collection_items WHERE collection_id = %s", (cid,))
            self._run_many(
                "INSERT INTO collection_items (collection_id, object_id, position) "
                "VALUES (%s, %s, %s)",
                [(cid, oid, pos) for pos, oid in enumerate(object_ids)],
            )
            self._run(
                "UPDATE collections SET updated_at = %s WHERE id = %s",
                (self.now(), cid),
            )

    def get_collection_items(self, cid: str) -> list:
        return self._all(
            "SELECT o.*, i.position FROM collection_items i "
            "JOIN objects o ON o.id = i.object_id "
            "WHERE i.collection_id = %s ORDER BY i.position", (cid,)
        )

    def delete_collection(self, cid: str) -> None:
        with self._transaction():
            self._run("DELETE FROM collection_items WHERE collection_id = %s", (cid,))
            self._run("DELETE FROM collections WHERE id = %s", (cid,))


    # -- per-object analytics -------------------------------------------
    def record_object_event(self, oid: str, period: str, kind: str,
                            size_bytes: int, now: int) -> None:
        column = {"view": "views", "download": "downloads",
                  "share": "share_opens"}[kind]
        self._run(
            "INSERT INTO object_usage_monthly (object_id, period, views, downloads, "
            "share_opens, egress_bytes, last_access_at) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT(object_id, period) DO UPDATE SET "
            f"{column} = object_usage_monthly.{column} + 1, "
            "egress_bytes = object_usage_monthly.egress_bytes + excluded.egress_bytes, "
            "last_access_at = excluded.last_access_at",
            (oid, period,
             1 if kind == "view" else 0,
             1 if kind == "download" else 0,
             1 if kind == "share" else 0,
             max(0, int(size_bytes)), now),
        )

    def get_object_usage(self, oid: str, period: str):
        return self._one(
            f"SELECT {OBJECT_USAGE_MONTHLY_COLUMNS} FROM object_usage_monthly WHERE object_id = %s AND period = %s",
            (oid, period),
        )

    def get_object_usage_totals(self, oid: str) -> dict:
        row = self._one(
            "SELECT COALESCE(SUM(views),0) AS views, "
            "COALESCE(SUM(downloads),0) AS downloads, "
            "COALESCE(SUM(share_opens),0) AS share_opens, "
            "COALESCE(SUM(egress_bytes),0) AS egress_bytes, "
            "MAX(last_access_at) AS last_access_at "
            "FROM object_usage_monthly WHERE object_id = %s", (oid,),
        )
        return row or {}


    # -- media jobs / HLS ------------------------------------------------
    def get_object_global(self, oid: str):
        return self._one(f"SELECT {OBJECTS_COLUMNS} FROM objects WHERE id = %s", (oid,))

    def enqueue_media_job(self, jid: str, oid: str, kind: str) -> str:
        row = self._one(
            "SELECT id FROM media_jobs WHERE object_id = %s AND kind = %s "
            "AND status IN ('queued', 'processing') ORDER BY created_at DESC LIMIT 1",
            (oid, kind),
        )
        if row is not None:
            return row["id"]
        now = self.now()
        self._run(
            "INSERT INTO media_jobs (id, object_id, kind, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s)", (jid, oid, kind, now, now),
        )
        return jid

    def claim_media_job(self, lease_until: int):
        now = self.now()
        row = self._one(
            f"SELECT {MEDIA_JOBS_COLUMNS} FROM media_jobs WHERE status = 'queued' "
            "ORDER BY created_at LIMIT 1"
        )
        if row is None:
            return None
        changed = self._run(
            "UPDATE media_jobs SET status = 'processing', attempts = attempts + 1, "
            "lease_until = %s, updated_at = %s WHERE id = %s AND status = 'queued'",
            (lease_until, now, row["id"]),
        )
        return row if changed else None

    def finish_media_job(self, jid: str, status: str, error=None) -> None:
        self._run(
            "UPDATE media_jobs SET status = %s, error = %s, lease_until = NULL, "
            "updated_at = %s WHERE id = %s", (status, error, self.now(), jid),
        )

    def get_media_job(self, oid: str, kind: str):
        return self._one(
            "SELECT id, object_id, kind, status, attempts, error, lease_until, "
            "created_at, updated_at FROM media_jobs "
            "WHERE object_id = %s AND kind = %s ORDER BY created_at DESC LIMIT 1",
            (oid, kind),
        )

    def upsert_media_rendition(
        self, rid: str, oid: str, kind: str, object_key: str, content_type: str,
        *, index_key: str | None = None, width: int | None = None,
        height: int | None = None, tile_width: int | None = None,
        tile_height: int | None = None, tile_count: int | None = None,
        interval_seconds: float | None = None, duration_seconds: float | None = None,
    ) -> None:
        now = self.now()
        self._run(
            "INSERT INTO media_renditions (id, object_id, kind, object_key, "
            "content_type, index_key, width, height, tile_width, tile_height, "
            "tile_count, interval_seconds, duration_seconds, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT(object_id, kind) DO UPDATE SET "
            "object_key = excluded.object_key, content_type = excluded.content_type, "
            "index_key = excluded.index_key, width = excluded.width, "
            "height = excluded.height, tile_width = excluded.tile_width, "
            "tile_height = excluded.tile_height, tile_count = excluded.tile_count, "
            "interval_seconds = excluded.interval_seconds, "
            "duration_seconds = excluded.duration_seconds, "
            "updated_at = excluded.updated_at",
            (rid, oid, kind, object_key, content_type, index_key, width, height,
             tile_width, tile_height, tile_count, interval_seconds,
             duration_seconds, now, now),
        )

    def get_media_rendition(self, oid: str, kind: str):
        return self._one(
            "SELECT id, object_id, kind, object_key, content_type, index_key, "
            "width, height, tile_width, tile_height, tile_count, "
            "interval_seconds, duration_seconds, created_at, updated_at "
            "FROM media_renditions WHERE object_id = %s AND kind = %s LIMIT 1",
            (oid, kind),
        )

    def list_media_renditions(self, oid: str) -> list[dict]:
        return self._all(
            "SELECT id, object_id, kind, object_key, content_type, index_key, "
            "width, height, tile_width, tile_height, tile_count, "
            "interval_seconds, duration_seconds, created_at, updated_at "
            "FROM media_renditions WHERE object_id = %s ORDER BY kind",
            (oid,),
        )

    def delete_media_renditions(self, oid: str) -> None:
        self._run("DELETE FROM media_renditions WHERE object_id = %s", (oid,))

    def set_object_hls(self, oid: str, status: str, prefix: str | None) -> None:
        self._run(
            "UPDATE objects SET hls_status = %s, hls_prefix = %s, updated_at = %s "
            "WHERE id = %s", (status, prefix, self.now(), oid),
        )

    def set_object_subtitle(self, oid: str, subtitle_id: str | None) -> None:
        self._run(
            "UPDATE objects SET subtitle_object_id = %s, updated_at = %s WHERE id = %s",
            (subtitle_id, self.now(), oid),
        )

    # -- audio classification jobs (bac à sable) -------------------------
    def enqueue_audio_classification(self, jid: str, oid: str, space_id: str) -> str:
        row = self._one(
            "SELECT id FROM audio_classification_jobs WHERE object_id = %s "
            "AND status IN ('queued', 'processing') ORDER BY created_at DESC LIMIT 1",
            (oid,),
        )
        if row is not None:
            return row["id"]
        now = self.now()
        self._run(
            "INSERT INTO audio_classification_jobs "
            "(id, object_id, space_id, status, attempts, created_at, updated_at) "
            "VALUES (%s, %s, %s, 'queued', 0, %s, %s)",
            (jid, oid, space_id, now, now),
        )
        return jid

    def claim_audio_classification_job(self, lease_until: int, max_attempts: int = 5):
        now = self.now()
        row = self._one(
            f"SELECT {AUDIO_CLASSIFICATION_JOBS_COLUMNS} FROM audio_classification_jobs "
            "WHERE status = 'queued' AND attempts < %s "
            "ORDER BY created_at LIMIT 1",
            (max_attempts,),
        )
        if row is None:
            return None
        changed = self._run(
            "UPDATE audio_classification_jobs SET status = 'processing', "
            "attempts = attempts + 1, lease_until = %s, updated_at = %s, error = NULL "
            "WHERE id = %s AND status = 'queued'",
            (lease_until, now, row["id"]),
        )
        return row if changed else None

    def complete_audio_classification_job(self, jid: str, *, provider: str, model: str,
                                          confidence: float | None, suggested_category: str | None,
                                          suggested_themes: str | None, suggested_language: str | None,
                                          suggested_folder: str | None, quality_json: str | None,
                                          transcript_excerpt: str | None, reason: str | None,
                                          result_json: str | None, status: str = "needs_review") -> None:
        self._run(
            "UPDATE audio_classification_jobs SET status = %s, provider = %s, model = %s, "
            "confidence = %s, suggested_category = %s, suggested_themes = %s, "
            "suggested_language = %s, suggested_folder = %s, quality_json = %s, "
            "transcript_excerpt = %s, reason = %s, result_json = %s, error = NULL, "
            "lease_until = NULL, updated_at = %s WHERE id = %s",
            (status, provider, model, confidence, suggested_category, suggested_themes,
             suggested_language, suggested_folder, quality_json, transcript_excerpt,
             reason, result_json, self.now(), jid),
        )

    def fail_audio_classification_job(self, jid: str, error: str, *, requeue: bool = False) -> None:
        status = "queued" if requeue else "failed"
        self._run(
            "UPDATE audio_classification_jobs SET status = %s, error = %s, "
            "lease_until = NULL, updated_at = %s WHERE id = %s",
            (status, error[:1000], self.now(), jid),
        )

    def get_audio_classification_job(self, jid: str):
        return self._one(f"SELECT {AUDIO_CLASSIFICATION_JOBS_COLUMNS} FROM audio_classification_jobs WHERE id = %s", (jid,))

    def get_latest_audio_classification_job(self, oid: str):
        return self._one(
            f"SELECT {AUDIO_CLASSIFICATION_JOBS_COLUMNS} FROM audio_classification_jobs WHERE object_id = %s "
            "ORDER BY created_at DESC LIMIT 1", (oid,),
        )

    def list_audio_classification_jobs(self, space_id: str, *, status: str | None = None,
                                       limit: int = 100, offset: int = 0) -> list:
        limit = max(1, min(int(limit), 200))
        offset = max(0, int(offset))
        if status:
            return self._all(
                "SELECT j.*, o.display_name, o.content_type, o.size_bytes, o.bucket, o.object_key "
                "FROM audio_classification_jobs j "
                "LEFT JOIN objects o ON o.id = j.object_id "
                "WHERE j.space_id = %s AND j.status = %s "
                "ORDER BY j.created_at DESC LIMIT %s OFFSET %s",
                (space_id, status, limit, offset),
            )
        return self._all(
            "SELECT j.*, o.display_name, o.content_type, o.size_bytes, o.bucket, o.object_key "
            "FROM audio_classification_jobs j "
            "LEFT JOIN objects o ON o.id = j.object_id "
            "WHERE j.space_id = %s ORDER BY j.created_at DESC LIMIT %s OFFSET %s",
            (space_id, limit, offset),
        )

    def review_audio_classification_job(self, jid: str, *, status: str, reviewed_by: str) -> bool:
        changed = self._run(
            "UPDATE audio_classification_jobs SET status = %s, reviewed_by = %s, "
            "reviewed_at = %s, updated_at = %s WHERE id = %s "
            "AND status IN ('needs_review', 'failed')",
            (status, reviewed_by, self.now(), self.now(), jid),
        )
        return bool(changed)

    def save_audio_classification_correction(self, jid: str, correction_json: str) -> None:
        self._run(
            "UPDATE audio_classification_jobs SET result_json = %s, updated_at = %s WHERE id = %s",
            (correction_json, self.now(), jid),
        )

    def list_unclassified_audio_object_ids(self, space_id: str, *, limit: int = 100) -> list[str]:
        limit = max(1, min(int(limit), 500))
        rows = self._all(
            "SELECT o.id FROM objects o "
            "WHERE o.space_id = %s AND o.status = 'available' AND o.content_type LIKE 'audio/%%' "
            "AND NOT EXISTS ("
            "  SELECT 1 FROM audio_classification_jobs j "
            "  WHERE j.object_id = o.id AND j.status IN ('queued','processing','needs_review','accepted')"
            ") ORDER BY o.created_at DESC LIMIT %s",
            (space_id, limit),
        )
        return [r["id"] for r in rows]

    def stats(self) -> dict:
        objects = {
            row["status"]: row["n"]
            for row in self._all("SELECT status, COUNT(*) AS n FROM objects GROUP BY status")
        }
        counts = {
            "applications": "SELECT COUNT(*) AS n FROM applications",
            "spaces": "SELECT COUNT(*) AS n FROM spaces",
            "buckets": "SELECT COUNT(*) AS n FROM buckets",
            "service_identities": "SELECT COUNT(*) AS n FROM service_identities",
            "active_service_identities": (
                "SELECT COUNT(*) AS n FROM service_identities WHERE revoked_at IS NULL"
            ),
        }
        stats = {"objects_by_status": objects}
        for key, sql in counts.items():
            stats[key] = self._one_required(sql)["n"]
        return stats

    # -- import jobs ------------------------------------------------------
    def create_import_job(
        self, jid: str, space_id: str, application_id: str, created_by: str,
        total_items: int,
    ) -> str:
        now = self.now()
        self._run(
            "INSERT INTO import_jobs (id, space_id, application_id, created_by, "
            "status, total_items, processed_items, failed_items, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, 'queued', %s, 0, 0, %s, %s)",
            (jid, space_id, application_id, created_by, total_items, now, now),
        )
        return jid

    def get_import_job(self, jid: str, *, space_id: str) -> dict | None:
        return self._one(
            f"SELECT {IMPORT_JOBS_COLUMNS} FROM import_jobs WHERE id = %s AND space_id = %s",
            (jid, space_id),
        )

    def list_import_jobs(
        self, *, space_id: str, status: str | None = None,
        limit: int = 50,
    ) -> list:
        if status is None:
            rows = self._all(
                f"SELECT {IMPORT_JOBS_COLUMNS} FROM import_jobs WHERE space_id = %s "
                "ORDER BY created_at DESC LIMIT %s",
                (space_id, limit),
            )
        else:
            rows = self._all(
                f"SELECT {IMPORT_JOBS_COLUMNS} FROM import_jobs WHERE space_id = %s AND status = %s "
                "ORDER BY created_at DESC LIMIT %s",
                (space_id, status, limit),
            )
        return rows

    def update_import_job(
        self, jid: str, *, status: str | None = None,
        processed_items: int | None = None,
        failed_items: int | None = None,
        summary: str | None = None,
        worker_error: str | None = None,
    ) -> None:
        fields = []
        params: list = []
        if status is not None:
            fields.append("status = %s")
            params.append(status)
        if processed_items is not None:
            fields.append("processed_items = %s")
            params.append(processed_items)
        if failed_items is not None:
            fields.append("failed_items = %s")
            params.append(failed_items)
        if summary is not None:
            fields.append("summary = %s")
            params.append(summary)
        if worker_error is not None:
            fields.append("worker_error = %s")
            params.append(worker_error)
        if not fields:
            return
        fields.append("updated_at = %s")
        params.append(self.now())
        params.append(jid)
        self._run(
            f"UPDATE import_jobs SET {', '.join(fields)} WHERE id = %s",
            tuple(params),
        )

    def cancel_import_job(self, jid: str, *, space_id: str) -> bool:
        """Mark a queued/running job as cancelled. Idempotent: returns True if
        the job exists and is now cancelled (even if it already was)."""
        row = self._one(
            "SELECT status FROM import_jobs WHERE id = %s AND space_id = %s",
            (jid, space_id),
        )
        if row is None:
            return False
        if row["status"] == "cancelled":
            return True  # already cancelled: idempotent
        updated = self._run(
            "UPDATE import_jobs SET status = 'cancelled', updated_at = %s, lease_until = NULL "
            "WHERE id = %s AND space_id = %s AND status IN ('queued', 'running')",
            (self.now(), jid, space_id),
        )
        return updated > 0

    def claim_import_job(self, now: int, lease_until: int) -> dict | None:
        """Claim the oldest queued job, or a running job whose lease expired."""
        return self._one(
            "UPDATE import_jobs SET status = 'running', "
            "attempts = COALESCE(attempts, 0) + 1, "
            "started_at = COALESCE(started_at, %s), "
            "lease_until = %s, worker_error = NULL, updated_at = %s "
            "WHERE id = (SELECT id FROM import_jobs WHERE "
            "status = 'queued' OR (status = 'running' AND "
            "(lease_until IS NULL OR lease_until < %s)) "
            "ORDER BY created_at ASC LIMIT 1 FOR UPDATE SKIP LOCKED) "
            f"RETURNING {IMPORT_JOBS_COLUMNS}",
            (now, lease_until, now, now),
        )

    def renew_import_job_lease(self, jid: str, lease_until: int) -> bool:
        updated = self._run(
            "UPDATE import_jobs SET lease_until = %s, updated_at = %s "
            "WHERE id = %s AND status = 'running'",
            (lease_until, self.now(), jid),
        )
        return updated == 1

    def get_import_job_by_id(self, jid: str) -> dict | None:
        return self._one(f"SELECT {IMPORT_JOBS_COLUMNS} FROM import_jobs WHERE id = %s", (jid,))

    # -- subscription mirror (pushed by the audiobook service) ------------
    def upsert_subscription_entitlement(
        self, user_id: str, email: str, plan_code: str, status: str,
        period_end: int, event_id: str, now: int,
    ) -> bool:
        """PostgreSQL mirror of ``Repository.upsert_subscription_entitlement``.

        ``False`` when the event was already applied for this account or is
        older than the stored one; a stale event never overwrites a fresher
        state.
        """
        with self._transaction():
            seen = self._one(
                "SELECT 1 AS ok FROM subscription_entitlements "
                "WHERE user_id = %s AND event_id = %s",
                (user_id, event_id),
            )
            if seen is not None:
                return False
            updated = self._run(
                "INSERT INTO subscription_entitlements "
                "(user_id, email, plan_code, status, period_end, event_id, updated_at) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) "
                "ON CONFLICT (user_id) DO UPDATE SET "
                "email = EXCLUDED.email, plan_code = EXCLUDED.plan_code, "
                "status = EXCLUDED.status, period_end = EXCLUDED.period_end, "
                "event_id = EXCLUDED.event_id, updated_at = EXCLUDED.updated_at "
                "WHERE EXCLUDED.period_end >= subscription_entitlements.period_end",
                (user_id, email, plan_code, status, period_end, event_id, now),
            )
            return updated == 1

    def get_active_subscription_entitlement(self, user_id: str, now: int) -> dict | None:
        """PostgreSQL mirror of ``Repository.get_active_subscription_entitlement``."""
        return self._one(
            f"SELECT {SUBSCRIPTION_ENTITLEMENTS_COLUMNS} FROM subscription_entitlements "
            "WHERE user_id = %s AND status = 'active' AND period_end > %s",
            (user_id, now),
        )

# -- portal subscriptions (KKiaPay) -----------------------------------
    def create_payment_order(
        self, user_id: str, *, plan_code: str, plan_version: str,
        period_months: int, amount_xof: int, currency: str,
        idempotency_key: str, expires_at: int,
    ) -> dict:
        """PostgreSQL mirror of ``Repository.create_payment_order``."""
        now = self.now()
        self._run(
            "INSERT INTO payment_orders (id, user_id, provider, plan_code, "
            "plan_version, period_months, currency, amount_xof, idempotency_key, "
            "expires_at, created_at, updated_at) "
            "VALUES (%s, %s, 'kkiapay', %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (user_id, idempotency_key) DO NOTHING",
            (self.new_id(), user_id, plan_code, plan_version, period_months,
             currency, amount_xof, idempotency_key, expires_at, now, now),
        )
        row = self._one(
            f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE user_id = %s AND idempotency_key = %s",
            (user_id, idempotency_key),
        )
        assert row is not None  # the unique key guarantees a row
        return row

    def get_payment_order(self, order_id: str) -> dict | None:
        return self._one(f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s", (order_id,))

    def get_payment_order_for_user(self, order_id: str, user_id: str) -> dict | None:
        return self._one(
            f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s AND user_id = %s",
            (order_id, user_id),
        )

    def list_payment_orders(self, user_id: str, limit: int = 20) -> list[dict]:
        return list(self._all(
            f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE user_id = %s "
            "ORDER BY created_at DESC LIMIT %s",
            (user_id, max(1, min(int(limit), 100))),
        ))

    def record_payment_event(
        self, *, provider: str, event_type: str, transaction_id: str,
        payload: str, order_id: str | None = None,
    ) -> tuple[dict, bool]:
        """PostgreSQL mirror of ``Repository.record_payment_event``."""
        created = self._run(
            "INSERT INTO payment_events (id, provider, event_type, transaction_id, "
            "order_id, payload, created_at) VALUES (%s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (provider, transaction_id, event_type) DO NOTHING",
            (self.new_id(), provider, event_type, transaction_id, order_id,
             payload, self.now()),
        )
        row = self._one(
            f"SELECT {PAYMENT_EVENTS_COLUMNS} FROM payment_events WHERE provider = %s AND transaction_id = %s "
            "AND event_type = %s", (provider, transaction_id, event_type),
        )
        assert row is not None  # the unique key guarantees a row
        return row, created == 1

    def set_payment_event_outcome(
        self, event_id: str, outcome: str, order_id: str | None = None,
    ) -> None:
        self._run(
            "UPDATE payment_events SET outcome = %s, order_id = COALESCE(%s, order_id), "
            "processed_at = %s WHERE id = %s",
            (outcome, order_id, self.now(), event_id),
        )

    def mark_payment_order_failed(
        self, order_id: str, *, failure_code: str = "", failure_message: str = "",
    ) -> bool:
        return self._run(
            "UPDATE payment_orders SET status = 'failed', failure_code = %s, "
            "failure_message = %s, updated_at = %s WHERE id = %s AND status = 'pending'",
            (failure_code[:120], failure_message[:500], self.now(), order_id),
        ) == 1

    def apply_successful_payment(
        self, order_id: str, *, transaction_id: str, payment_method: str = "",
        fees_xof: int = 0,
    ) -> dict:
        """PostgreSQL mirror of ``Repository.apply_successful_payment``.

        One transaction: the order row is locked (FOR UPDATE) and the listener's
        subscriptions are serialized with a transaction-scoped advisory lock, so
        two payments of the same listener never compute the same period.
        """
        with self._transaction():
            return self._apply_successful_payment(
                order_id, transaction_id, payment_method, fees_xof,
            )

    def _apply_successful_payment(
        self, order_id, transaction_id, payment_method, fees_xof,
    ) -> dict:
        order = self._one(
            f"SELECT {PAYMENT_ORDERS_COLUMNS} FROM payment_orders WHERE id = %s FOR UPDATE", (order_id,),
        )
        precheck = payment_precheck(order, transaction_id)
        if precheck is not None:
            if precheck["outcome"] == "replay":
                precheck["subscription"] = self.get_subscription(precheck["order"]["subscription_id"])
            return precheck
        assert order is not None  # payment_precheck answers a missing order
        self._one("SELECT pg_advisory_xact_lock(hashtext(%s))", (order["user_id"],))
        reused = self._one(
            "SELECT 1 FROM payment_orders WHERE provider = %s "
            "AND provider_transaction_id = %s AND id <> %s",
            (order["provider"], transaction_id, order_id),
        )
        if reused is not None:
            return {"outcome": "conflict", "order": order}
        now = self.now()
        paid_until = self.get_paid_until(order["user_id"])
        start, end = next_period(now, int(order["period_months"]), paid_until)
        sub = self._one(
            "SELECT id FROM subscriptions WHERE user_id = %s AND plan_code = %s "
            "AND status = 'active' ORDER BY current_period_end DESC LIMIT 1 FOR UPDATE",
            (order["user_id"], order["plan_code"]),
        )
        if sub is None:
            sub_id = self.new_id()
            self._run(
                "INSERT INTO subscriptions (id, user_id, plan_code, plan_version, "
                "status, provider, current_period_start, current_period_end, "
                "created_at, updated_at) "
                "VALUES (%s, %s, %s, %s, 'active', %s, %s, %s, %s, %s)",
                (sub_id, order["user_id"], order["plan_code"], order["plan_version"],
                 order["provider"], start, end, now, now),
            )
        else:
            sub_id = sub["id"]
            self._run(
                "UPDATE subscriptions SET current_period_end = %s, "
                "plan_version = %s, updated_at = %s WHERE id = %s",
                (end, order["plan_version"], now, sub_id),
            )
        self._run(
            "UPDATE payment_orders SET status = 'paid', provider_transaction_id = %s, "
            "payment_method = %s, fees_xof = %s, paid_at = %s, subscription_id = %s, "
            "updated_at = %s WHERE id = %s",
            (transaction_id, payment_method[:60], int(fees_xof), now, sub_id, now,
             order_id),
        )
        return {
            "outcome": "applied",
            "order": self.get_payment_order(order_id),
            "subscription": self.get_subscription(sub_id),
        }

    def get_subscription(self, subscription_id: str | None) -> dict | None:
        if not subscription_id:
            return None
        return self._one(f"SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions WHERE id = %s", (subscription_id,))

    def get_active_subscription(self, user_id: str, now: int | None = None) -> dict | None:
        at = self.now() if now is None else int(now)
        return self._one(
            f"SELECT {SUBSCRIPTIONS_COLUMNS} FROM subscriptions WHERE user_id = %s AND status = 'active' "
            "AND current_period_start <= %s AND current_period_end > %s "
            "ORDER BY current_period_end DESC LIMIT 1",
            (user_id, at, at),
        )

    def get_paid_until(self, user_id: str) -> int | None:
        row = self._one(
            "SELECT MAX(current_period_end) AS m FROM subscriptions "
            "WHERE user_id = %s AND status = 'active'", (user_id,),
        )
        return int(row["m"]) if row and row["m"] is not None else None
