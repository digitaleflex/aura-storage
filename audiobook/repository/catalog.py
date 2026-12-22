"""Repository: Catalog."""
from __future__ import annotations

from datetime import datetime
from typing import Any
from uuid import UUID

from ..errors import ConflictError, NotFoundError, ValidationError
from ..ids import new_id
from .base import BaseRepository
from .columns import (
    ASSETS_COLUMNS,
    CATEGORIES_COLUMNS,
    CHAPTERS_COLUMNS,
    CONTRACTS_COLUMNS,
    CONTRIBUTORS_COLUMNS,
    EBOOK_ASSETS_COLUMNS,
    EDITIONS_COLUMNS,
    EDITORIAL_COLLECTIONS_COLUMNS,
    RENDITIONS_COLUMNS,
    RIGHTS_WINDOWS_COLUMNS,
    TRACKS_COLUMNS,
    WORKS_COLUMNS,
)


class CatalogRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Catalog
    # ------------------------------------------------------------------
    def create_contributor(self, name: str, sort_name: str = "") -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO contributors (id, name, sort_name)
                    VALUES (%s, %s, %s)
                    RETURNING {CONTRIBUTORS_COLUMNS}
                    """,
                (new_id(), name.strip(), sort_name.strip() or name.strip()),
            )
            return cur.fetchone()

    def link_contributor(
        self, work_id: UUID, contributor_id: UUID, role: str, position: int = 0
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    INSERT INTO work_contributors
                      (work_id, contributor_id, role, position)
                    VALUES (%s, %s, %s, %s)
                    ON CONFLICT (work_id, contributor_id, role)
                    DO UPDATE SET position = EXCLUDED.position
                    """,
                (work_id, contributor_id, role, position),
            )

    def create_work(
        self,
        title: str,
        language: str,
        description: str = "",
        publication_year: int | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO works
                      (id, title, language, description, publication_year)
                    VALUES (%s, %s, %s, %s, %s)
                    RETURNING {WORKS_COLUMNS}
                    """,
                (new_id(), title.strip(), language.strip(), description, publication_year),
            )
            return cur.fetchone()

    def get_work(self, work_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {WORKS_COLUMNS} FROM works WHERE id = %s", (work_id,))
            return cur.fetchone()

    def set_work_status(self, work_id: UUID, status: str) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE works SET status = %s, updated_at = now()
                    WHERE id = %s RETURNING {WORKS_COLUMNS}
                    """,
                (status, work_id),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("work not found", code="WORK_NOT_FOUND")
            return row

    def get_contributors(self, work_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT c.id, c.name, c.sort_name, wc.role, wc.position
                    FROM work_contributors wc
                    JOIN contributors c ON c.id = wc.contributor_id
                    WHERE wc.work_id = %s
                    ORDER BY wc.role, wc.position, c.name
                    """,
                (work_id,),
            )
            return list(cur.fetchall())

    def create_asset(
        self,
        storage_object_id: str,
        *,
        kind: str = "source",
        content_type: str = "",
        size_bytes: int = -1,
        checksum_sha256: str = "",
        duration_ms: int | None = None,
        codec: str = "",
        status: str = "ready",
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO assets
                      (id, storage_object_id, kind, content_type, size_bytes,
                       checksum_sha256, duration_ms, codec, status, ready_at)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s,
                            CASE WHEN %s = 'ready' THEN now() ELSE NULL END)
                    RETURNING {ASSETS_COLUMNS}
                    """,
                (
                    new_id(),
                    storage_object_id,
                    kind,
                    content_type,
                    size_bytes,
                    checksum_sha256,
                    duration_ms,
                    codec,
                    status,
                    status,
                ),
            )
            return cur.fetchone()

    def create_rendition(
        self,
        asset_id: UUID,
        *,
        format: str,
        bitrate: int | None = None,
        status: str = "queued",
        storage_object_id: str | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO renditions (id, asset_id, format, bitrate, status, storage_object_id)
                VALUES (%s, %s, %s, %s, %s, %s)
                RETURNING {RENDITIONS_COLUMNS}
                """,
                (new_id(), asset_id, format, bitrate, status, storage_object_id),
            )
            return cur.fetchone()

    def get_rendition(self, rendition_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {RENDITIONS_COLUMNS} FROM renditions WHERE id = %s",
                (rendition_id,),
            )
            return cur.fetchone()

    def list_renditions(self, *, asset_id: UUID | None = None) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            if asset_id is None:
                cur.execute(f"SELECT {RENDITIONS_COLUMNS} FROM renditions ORDER BY id")
            else:
                cur.execute(
                    f"SELECT {RENDITIONS_COLUMNS} FROM renditions WHERE asset_id = %s ORDER BY id",
                    (asset_id,),
                )
            return list(cur.fetchall())

    def select_best_rendition(
        self,
        asset_id: UUID,
        *,
        formats: list[str] | None = None,
        codecs: list[str] | None = None,
        max_bitrate: int | None = None,
        capabilities: dict | None = None,
    ) -> dict | None:
        caps = dict(capabilities or {})
        if formats is not None:
            caps.setdefault("formats", formats)
        if codecs is not None:
            caps.setdefault("codecs", codecs)
        if max_bitrate is not None:
            caps.setdefault("max_bitrate", max_bitrate)
        renditions = self.list_renditions(asset_id=asset_id)
        ready = [
            r for r in renditions
            if str(r.get("status")) == "ready" and r.get("storage_object_id")
        ]
        if not ready:
            return None
        fmts = [str(x).lower() for x in (caps.get("formats") or caps.get("supported_formats") or [])]
        codecs_list = [str(x).lower() for x in (caps.get("codecs") or caps.get("supported_codecs") or [])]
        max_br = caps.get("max_bitrate", caps.get("maxBitrate"))
        has_caps = bool(fmts or codecs_list or max_br is not None or caps)
        compatible = []
        for r in ready:
            rfmt = str(r.get("format") or "").lower()
            if fmts or codecs_list:
                if rfmt not in fmts and rfmt not in codecs_list:
                    continue
            if max_br is not None and r.get("bitrate") is not None:
                try:
                    if int(r["bitrate"]) > int(max_br):
                        continue
                except (TypeError, ValueError):
                    pass
            compatible.append(r)
        if not compatible:
            if not has_caps:
                compatible = ready
            else:
                return None
        if not compatible:
            return None
        return max(compatible, key=lambda r: (int(r.get("bitrate") or 0), str(r.get("id") or "")))

    def mark_rendition_status(
        self, rendition_id: UUID, *, status: str, storage_object_id: str | None = None
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            assignments = ["status = %s"]
            values: list = [status]
            if storage_object_id is not None:
                assignments.append("storage_object_id = %s")
                values.append(storage_object_id)
            values.append(rendition_id)
            cur.execute(
                f"UPDATE renditions SET {', '.join(assignments)} WHERE id = %s RETURNING {RENDITIONS_COLUMNS}",
                tuple(values),
            )
            row = cur.fetchone()
            if row is None:
                from ..errors import NotFoundError
                raise NotFoundError("rendition not found", code="RENDITION_NOT_FOUND")
            return row

    def enqueue_asset_processing(
        self, *, asset_id: UUID, storage_object_id: str, request_id: str = ""
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            self._enqueue(
                cur,
                aggregate_type="asset",
                aggregate_id=str(asset_id),
                event_type="audio.asset.committed",
                payload={
                    "asset_id": str(asset_id),
                    "storage_object_id": storage_object_id,
                },
            )

    def get_asset(self, asset_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {ASSETS_COLUMNS} FROM assets WHERE id = %s", (asset_id,))
            return cur.fetchone()

    def list_assets(self, *, kind: str | None = None, status: str | None = None, limit: int | None = None) -> list[dict]:
        conditions: list[str] = []
        params: list[Any] = []
        if kind is not None:
            conditions.append("kind = %s")
            params.append(kind)
        if status is not None:
            conditions.append("status = %s")
            params.append(status)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        sql = f"SELECT {ASSETS_COLUMNS} FROM assets{where} ORDER BY created_at, id"
        if limit is not None:
            sql += " LIMIT %s"
            params.append(int(limit))
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(sql, tuple(params))
            return list(cur.fetchall())

    def count_assets(self, *, kind: str | None = None, status: str | None = None) -> int:
        conditions: list[str] = []
        params: list[Any] = []
        if kind is not None:
            conditions.append("kind = %s")
            params.append(kind)
        if status is not None:
            conditions.append("status = %s")
            params.append(status)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT count(*) AS n FROM assets{where}", tuple(params))
            row = cur.fetchone()
            return int((row or {}).get("n") or 0)

    def link_ebook_asset(
        self, edition_id: UUID, *, asset_id: UUID, format: str
    ) -> dict:
        if format not in {"epub", "pdf"}:
            raise ValidationError("unsupported ebook format", code="EBOOK_FORMAT_INVALID")
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute("SELECT id FROM editions WHERE id = %s", (edition_id,))
            if cur.fetchone() is None:
                raise NotFoundError("edition not found", code="EDITION_NOT_FOUND")
            cur.execute("SELECT id, kind, status FROM assets WHERE id = %s", (asset_id,))
            asset = cur.fetchone()
            if asset is None:
                raise NotFoundError("asset not found", code="ASSET_NOT_FOUND")
            if asset["kind"] != "ebook":
                raise ConflictError("asset is not an ebook", code="ASSET_NOT_EBOOK")
            cur.execute(
                f"""
                    INSERT INTO ebook_assets (edition_id, asset_id, format)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (edition_id, asset_id) DO UPDATE SET format = EXCLUDED.format
                    RETURNING {EBOOK_ASSETS_COLUMNS}
                    """,
                (edition_id, asset_id, format),
            )
            return cur.fetchone()

    def mark_asset_ready(self, asset_id: UUID) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE assets SET status = 'ready',
                      ready_at = COALESCE(ready_at, now())
                    WHERE id = %s RETURNING {ASSETS_COLUMNS}
                    """,
                (asset_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("asset not found", code="ASSET_NOT_FOUND")
            return row

    def create_edition(
        self,
        work_id: UUID,
        *,
        title: str,
        language: str,
        slug: str,
        description: str,
        duration_ms: int,
        publisher: str = "",
        publication_date=None,
        cover_asset_id: UUID | None = None,
        access_model: str = "free",
        publication_kind: str = "audiobook",
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO editions
                      (id, work_id, title, language, publisher, publication_date,
                       description, slug, duration_ms, cover_asset_id, access_model,
                       publication_kind)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {EDITIONS_COLUMNS}
                    """,
                (
                    new_id(),
                    work_id,
                    title.strip(),
                    language.strip(),
                    publisher,
                    publication_date,
                    description,
                    slug,
                    duration_ms,
                    cover_asset_id,
                    access_model,
                    publication_kind,
                ),
            )
            return cur.fetchone()

    def create_track(
        self,
        edition_id: UUID,
        *,
        position: int,
        title: str,
        start_ms: int,
        end_ms: int,
        asset_id: UUID | None,
        status: str = "ready",
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO tracks
                      (id, edition_id, position, title, start_ms, end_ms, asset_id, status)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {TRACKS_COLUMNS}
                    """,
                (new_id(), edition_id, position, title, start_ms, end_ms, asset_id, status),
            )
            return cur.fetchone()

    def create_chapter(
        self,
        edition_id: UUID,
        *,
        position: int,
        title: str,
        start_ms: int,
        end_ms: int,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO chapters
                      (id, edition_id, position, title, start_ms, end_ms)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING {CHAPTERS_COLUMNS}
                    """,
                (new_id(), edition_id, position, title, start_ms, end_ms),
            )
            return cur.fetchone()

    def create_rights_window(
        self,
        edition_id: UUID,
        *,
        starts_at: datetime,
        ends_at: datetime,
        territory_code: str = "WORLD",
        channel: str = "stream",
        status: str = "active",
        contract_id: UUID | None = None,
        max_downloads: int | None = None,
        allowed_formats: list[str] | None = None,
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO rights_windows
                      (id, edition_id, contract_id, territory_code, channel,
                       starts_at, ends_at, status, max_downloads, allowed_formats)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {RIGHTS_WINDOWS_COLUMNS}
                    """,
                (
                    new_id(),
                    edition_id,
                    contract_id,
                    territory_code,
                    channel,
                    starts_at,
                    ends_at,
                    status,
                    max_downloads,
                    allowed_formats,
                ),
            )
            return cur.fetchone()

    def get_edition(self, edition_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT e.*, w.title AS work_title, w.language AS work_language,
                           w.status AS work_status, w.description AS work_description
                    FROM editions e JOIN works w ON w.id = e.work_id
                    WHERE e.id = %s
                    """,
                (edition_id,),
            )
            return cur.fetchone()

    def get_edition_by_slug(self, slug: str) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT e.*, w.title AS work_title, w.language AS work_language,
                           w.status AS work_status, w.description AS work_description
                    FROM editions e JOIN works w ON w.id = e.work_id
                    WHERE e.slug = %s
                    """,
                (slug,),
            )
            return cur.fetchone()

    def get_edition_bundle(self, edition_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    SELECT e.*, w.title AS work_title, w.language AS work_language,
                           w.status AS work_status, w.description AS work_description
                    FROM editions e JOIN works w ON w.id = e.work_id
                    WHERE e.id = %s
                    """,
                (edition_id,),
            )
            edition = cur.fetchone()
            if edition is None:
                return None
            cur.execute(
                """
                    SELECT c.id, c.name, c.sort_name, wc.role, wc.position
                    FROM work_contributors wc
                    JOIN contributors c ON c.id = wc.contributor_id
                    WHERE wc.work_id = %s
                    ORDER BY wc.role, wc.position, c.name
                    """,
                (edition["work_id"],),
            )
            contributors = list(cur.fetchall())
            cur.execute(
                """
                    SELECT t.*, a.status AS asset_status, a.storage_object_id,
                           a.content_type, a.size_bytes, a.checksum_sha256,
                           a.duration_ms AS asset_duration_ms
                    FROM tracks t
                    LEFT JOIN assets a ON a.id = t.asset_id
                    WHERE t.edition_id = %s
                    ORDER BY t.position
                    """,
                (edition_id,),
            )
            tracks = list(cur.fetchall())
            cur.execute(
                """
                    SELECT a.id AS id, ea.edition_id, ea.asset_id, ea.format,
                           ea.created_at, a.status AS asset_status,
                           a.storage_object_id, a.content_type, a.size_bytes,
                           a.checksum_sha256
                    FROM ebook_assets ea
                    JOIN assets a ON a.id = ea.asset_id
                    WHERE ea.edition_id = %s
                    ORDER BY ea.format, ea.created_at
                    """,
                (edition_id,),
            )
            ebook_assets = list(cur.fetchall())
            cur.execute(
                f"""
                    SELECT {CHAPTERS_COLUMNS} FROM chapters WHERE edition_id = %s ORDER BY position
                    """,
                (edition_id,),
            )
            chapters = list(cur.fetchall())
            cur.execute(
                f"""
                    SELECT {RIGHTS_WINDOWS_COLUMNS} FROM rights_windows
                    WHERE edition_id = %s ORDER BY starts_at
                    """,
                (edition_id,),
            )
            rights = list(cur.fetchall())
            return {
                "edition": edition,
                "contributors": contributors,
                "tracks": tracks,
                "ebook_assets": ebook_assets,
                "chapters": chapters,
                "rights": rights,
            }

    def find_published_duplicates(self, edition_id: UUID) -> dict:
        """Return published editions (other than ``edition_id``) sharing assets.

        ``exact`` contains edition ids whose assets have an identical
        checksum; ``near`` contains edition ids whose assets have the same
        size (and content type) but a different checksum.
        """
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id, a.checksum_sha256, a.size_bytes, a.content_type
                FROM editions e
                JOIN tracks t ON t.edition_id = e.id
                JOIN assets a ON a.id = t.asset_id
                WHERE e.status = 'published' AND e.id <> %s
                UNION ALL
                SELECT e.id, a.checksum_sha256, a.size_bytes, a.content_type
                FROM editions e
                JOIN ebook_assets ea ON ea.edition_id = e.id
                JOIN assets a ON a.id = ea.asset_id
                WHERE e.status = 'published' AND e.id <> %s
                """,
                (edition_id, edition_id),
            )
            other_rows = list(cur.fetchall())
            cur.execute(
                """
                SELECT a.checksum_sha256, a.size_bytes, a.content_type
                FROM tracks t
                JOIN assets a ON a.id = t.asset_id
                WHERE t.edition_id = %s
                UNION
                SELECT a.checksum_sha256, a.size_bytes, a.content_type
                FROM ebook_assets ea
                JOIN assets a ON a.id = ea.asset_id
                WHERE ea.edition_id = %s
                """,
                (edition_id, edition_id),
            )
            own_rows = list(cur.fetchall())

        own_checksums = {r["checksum_sha256"] for r in own_rows if r.get("checksum_sha256")}
        own_sizes = {(r.get("size_bytes"), r.get("content_type")) for r in own_rows}

        exact: set = set()
        near: set = set()
        for row in other_rows:
            if row.get("checksum_sha256") and row["checksum_sha256"] in own_checksums:
                exact.add(row["id"])
            elif (row.get("size_bytes"), row.get("content_type")) in own_sizes:
                near.add(row["id"])
        near -= exact
        return {"exact": sorted(exact, key=str), "near": sorted(near, key=str)}

    def publish_edition(self, edition_id: UUID) -> dict:
        with (
            self.db.transaction() as conn,
            conn.cursor() as cur,
        ):
            cur.execute(
                f"""
                UPDATE editions
                SET status = 'published', published_at = now(),
                    updated_at = now(), version = version + 1
                WHERE id = %s
                  AND status IN ('draft','metadata_complete','assets_pending','validation','approved')
                RETURNING {EDITIONS_COLUMNS}
                """,
                (edition_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "edition cannot be published from its current state",
                    code="EDITION_STATE_CONFLICT",
                )
            self._enqueue(
                cur,
                aggregate_type="edition",
                aggregate_id=str(edition_id),
                event_type="catalog.edition.published",
                payload={
                    "edition_id": str(edition_id),
                    "work_id": str(row["work_id"]),
                    "published_at": row["published_at"],
                },
            )
            return row

    def list_catalog(
        self, *, language: str | None = None, limit: int = 50, offset: int = 0
    ) -> list[dict]:
        limit = max(1, min(limit, 100))
        offset = max(0, offset)
        with self.db.connect() as conn, conn.cursor() as cur:
            if language:
                cur.execute(
                    """
                        SELECT e.*, w.title AS work_title, w.language AS work_language,
                               w.status AS work_status,
                               (SELECT count(*) FROM tracks t WHERE t.edition_id = e.id)
                                 AS track_count,
                               (SELECT count(*) FROM tracks t
                                  JOIN assets a ON a.id = t.asset_id
                                  WHERE t.edition_id = e.id
                                    AND t.status = 'ready' AND a.status = 'ready')
                                 AS ready_track_count,
                                (SELECT count(*) FROM ebook_assets ea
                                 JOIN assets a ON a.id = ea.asset_id
                                 WHERE ea.edition_id = e.id AND a.status = 'ready')
                                  AS ebook_asset_count
                        FROM editions e JOIN works w ON w.id = e.work_id
                        WHERE e.status = 'published' AND e.language = %s
                        ORDER BY e.published_at DESC NULLS LAST, e.id
                        LIMIT %s OFFSET %s
                        """,
                    (language, limit, offset),
                )
            else:
                cur.execute(
                    """
                        SELECT e.*, w.title AS work_title, w.language AS work_language,
                               w.status AS work_status,
                               (SELECT count(*) FROM tracks t WHERE t.edition_id = e.id)
                                 AS track_count,
                               (SELECT count(*) FROM tracks t
                                  JOIN assets a ON a.id = t.asset_id
                                  WHERE t.edition_id = e.id
                                    AND t.status = 'ready' AND a.status = 'ready')
                                 AS ready_track_count,
                                (SELECT count(*) FROM ebook_assets ea
                                 JOIN assets a ON a.id = ea.asset_id
                                 WHERE ea.edition_id = e.id AND a.status = 'ready')
                                  AS ebook_asset_count
                        FROM editions e JOIN works w ON w.id = e.work_id
                        WHERE e.status = 'published'
                        ORDER BY e.published_at DESC NULLS LAST, e.id
                        LIMIT %s OFFSET %s
                        """,
                    (limit, offset),
                )
            return list(cur.fetchall())

    def latest_published_edition(self, work_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    SELECT {EDITIONS_COLUMNS} FROM editions
                    WHERE work_id = %s AND status = 'published'
                    ORDER BY published_at DESC NULLS LAST, id
                    LIMIT 1
                    """,
                (work_id,),
            )
            return cur.fetchone()


    # ------------------------------------------------------------------
    # Catalog completion (Lot 1): suspension, categories, editorial collections
    # ------------------------------------------------------------------
    def suspend_edition(self, edition_id: UUID) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE editions
                    SET status = 'suspended', suspended_at = now(), updated_at = now(),
                        version = version + 1
                    WHERE id = %s AND status = 'published'
                    RETURNING {EDITIONS_COLUMNS}
                    """,
                (edition_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "edition cannot be suspended from its current state",
                    code="EDITION_STATE_CONFLICT",
                )
            self._enqueue(
                cur,
                aggregate_type="edition",
                aggregate_id=str(edition_id),
                event_type="catalog.edition.suspended",
                payload={"edition_id": str(edition_id)},
            )
            return row

    def unsuspend_edition(self, edition_id: UUID) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE editions
                    SET status = 'published', suspended_at = NULL, updated_at = now(),
                        version = version + 1
                    WHERE id = %s AND status = 'suspended'
                    RETURNING {EDITIONS_COLUMNS}
                    """,
                (edition_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "edition cannot be unsuspended from its current state",
                    code="EDITION_STATE_CONFLICT",
                )
            self._enqueue(
                cur,
                aggregate_type="edition",
                aggregate_id=str(edition_id),
                event_type="catalog.edition.unsuspended",
                payload={"edition_id": str(edition_id)},
            )
            return row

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
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO contracts
                      (id, name, licensor, territory_scope, starts_at, ends_at, status, notes)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {CONTRACTS_COLUMNS}
                    """,
                (
                    new_id(),
                    name,
                    licensor,
                    territory_scope,
                    starts_at,
                    ends_at,
                    status,
                    notes,
                ),
            )
            return cur.fetchone()

    def list_contracts(self) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {CONTRACTS_COLUMNS} FROM contracts ORDER BY created_at DESC"
            )
            return list(cur.fetchall())

    def get_contract(self, contract_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {CONTRACTS_COLUMNS} FROM contracts WHERE id = %s", (contract_id,)
            )
            return cur.fetchone()

    def create_category(self, slug: str, name: str, description: str = "") -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO categories (id, slug, name, description)
                    VALUES (%s, %s, %s, %s)
                    RETURNING {CATEGORIES_COLUMNS}
                    """,
                (new_id(), slug, name, description),
            )
            return cur.fetchone()

    def list_categories(self) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(f"SELECT {CATEGORIES_COLUMNS} FROM categories ORDER BY name")
            return list(cur.fetchall())

    def link_work_category(
        self, work_id: UUID, category_id: UUID, position: int = 0
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    INSERT INTO work_categories (work_id, category_id, position)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (work_id, category_id)
                    DO UPDATE SET position = EXCLUDED.position
                    """,
                (work_id, category_id, position),
            )

    def create_editorial_collection(
        self, slug: str, title: str, description: str = ""
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    INSERT INTO editorial_collections (id, slug, title, description)
                    VALUES (%s, %s, %s, %s)
                    RETURNING {EDITORIAL_COLLECTIONS_COLUMNS}
                    """,
                (new_id(), slug, title, description),
            )
            return cur.fetchone()

    def add_editorial_collection_item(
        self, collection_id: UUID, edition_id: UUID, position: int = 0
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                """
                    INSERT INTO editorial_collection_items
                      (collection_id, edition_id, position)
                    VALUES (%s, %s, %s)
                    ON CONFLICT (collection_id, edition_id)
                    DO UPDATE SET position = EXCLUDED.position
                    """,
                (collection_id, edition_id, position),
            )

    def publish_editorial_collection(self, collection_id: UUID) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                    UPDATE editorial_collections
                    SET status = 'published', published_at = now(), updated_at = now()
                    WHERE id = %s AND status IN ('draft', 'archived')
                    RETURNING {EDITORIAL_COLLECTIONS_COLUMNS}
                    """,
                (collection_id,),
            )
            row = cur.fetchone()
            if row is None:
                raise ConflictError(
                    "editorial collection cannot be published",
                    code="COLLECTION_STATE_CONFLICT",
                )
            return row

    def list_editorial_collections(self, *, published_only: bool = False) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            if published_only:
                cur.execute(
                    f"""
                        SELECT {EDITORIAL_COLLECTIONS_COLUMNS} FROM editorial_collections
                        WHERE status = 'published'
                        ORDER BY published_at DESC NULLS LAST, title
                        """
                )
            else:
                cur.execute(
                    f"SELECT {EDITORIAL_COLLECTIONS_COLUMNS} FROM editorial_collections ORDER BY created_at DESC"
                )
            return list(cur.fetchall())
