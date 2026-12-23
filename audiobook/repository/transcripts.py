"""Repository: transcription, searchable segments and chapter proposals."""
from __future__ import annotations

from typing import Any
from uuid import UUID

from ..errors import ConflictError, NotFoundError
from ..ids import new_id
from .base import BaseRepository
from .columns import (
    CHAPTER_PROPOSALS_COLUMNS,
    TRANSCRIPTS_COLUMNS,
    TRANSCRIPT_SEGMENTS_COLUMNS,
)

_EVENT_TRANSCRIPTION_REQUESTED = "audio.transcription.requested"

_UPDATABLE_TRANSCRIPT_FIELDS = {
    "status",
    "model",
    "language",
    "language_probability",
    "duration_ms",
    "storage_object_id",
    "summary_draft",
    "reviewed_summary",
    "error",
}


class TranscriptionRepository(BaseRepository):
    # ------------------------------------------------------------------
    # Transcripts
    # ------------------------------------------------------------------
    def create_transcript(
        self,
        asset_id: UUID,
        *,
        track_id: UUID | None = None,
        edition_id: UUID | None = None,
        model: str = "",
        status: str = "queued",
    ) -> dict:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                INSERT INTO transcripts
                  (id, asset_id, track_id, edition_id, status, model)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (asset_id) DO UPDATE SET
                  track_id = COALESCE(EXCLUDED.track_id, transcripts.track_id),
                  edition_id = COALESCE(EXCLUDED.edition_id, transcripts.edition_id),
                  model = CASE WHEN EXCLUDED.model <> '' THEN EXCLUDED.model
                               ELSE transcripts.model END,
                  updated_at = now()
                RETURNING {TRANSCRIPTS_COLUMNS}
                """,
                (new_id(), asset_id, track_id, edition_id, status, model),
            )
            return cur.fetchone()

    def get_transcript(self, transcript_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {TRANSCRIPTS_COLUMNS} FROM transcripts WHERE id = %s",
                (transcript_id,),
            )
            return cur.fetchone()

    def get_transcript_by_asset(self, asset_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {TRANSCRIPTS_COLUMNS} FROM transcripts WHERE asset_id = %s",
                (asset_id,),
            )
            return cur.fetchone()

    def list_transcripts(
        self,
        *,
        edition_id: UUID | None = None,
        asset_id: UUID | None = None,
        status: str | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[dict]:
        conditions: list[str] = []
        params: list[Any] = []
        if edition_id is not None:
            conditions.append("edition_id = %s")
            params.append(edition_id)
        if asset_id is not None:
            conditions.append("asset_id = %s")
            params.append(asset_id)
        if status:
            conditions.append("status = %s")
            params.append(status)
        where = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        params.extend([max(1, min(int(limit), 200)), max(0, int(offset))])
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {TRANSCRIPTS_COLUMNS} FROM transcripts{where} "
                "ORDER BY created_at DESC, id LIMIT %s OFFSET %s",
                tuple(params),
            )
            return list(cur.fetchall())

    def update_transcript(self, transcript_id: UUID, **fields: Any) -> dict:
        unknown = set(fields) - _UPDATABLE_TRANSCRIPT_FIELDS
        if unknown:
            raise ValueError(f"unsupported transcript fields: {sorted(unknown)}")
        assignments = [f"{name} = %s" for name in fields]
        assignments.append("updated_at = now()")
        values = list(fields.values()) + [transcript_id]
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"UPDATE transcripts SET {', '.join(assignments)} "
                f"WHERE id = %s RETURNING {TRANSCRIPTS_COLUMNS}",
                tuple(values),
            )
            row = cur.fetchone()
            if row is None:
                raise NotFoundError("transcript not found", code="TRANSCRIPT_NOT_FOUND")
            return row

    # ------------------------------------------------------------------
    # Segments
    # ------------------------------------------------------------------
    def replace_segments(
        self, transcript_id: UUID, object_id: str, segments: list[dict]
    ) -> int:
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                "DELETE FROM transcript_segments WHERE transcript_id = %s",
                (transcript_id,),
            )
            rows = [
                (
                    transcript_id,
                    object_id,
                    index,
                    int(segment.get("start_ms") or 0),
                    max(
                        int(segment.get("start_ms") or 0),
                        int(segment.get("end_ms") or 0),
                    ),
                    str(segment.get("text") or "").strip(),
                )
                for index, segment in enumerate(segments)
                if str(segment.get("text") or "").strip()
            ]
            if rows:
                cur.executemany(
                    """
                    INSERT INTO transcript_segments
                      (transcript_id, object_id, position, start_ms, end_ms, text)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    rows,
                )
            return len(rows)

    def list_segments(self, transcript_id: UUID, *, limit: int = 20_000) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {TRANSCRIPT_SEGMENTS_COLUMNS} FROM transcript_segments "
                "WHERE transcript_id = %s ORDER BY start_ms, position LIMIT %s",
                (transcript_id, max(1, min(int(limit), 50_000))),
            )
            return list(cur.fetchall())

    def search_segments(
        self,
        query: str,
        *,
        edition_id: UUID | None = None,
        limit: int = 20,
        offset: int = 0,
    ) -> list[dict]:
        """Full-text search restricted to ready transcripts of published editions."""
        edition_clause = ""
        params: list[Any] = [query, query]
        if edition_id is not None:
            edition_clause = "AND t.edition_id = %s"
            params.append(edition_id)
        params.extend([max(1, min(int(limit), 100)), max(0, int(offset))])
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                WITH matched AS (
                  SELECT s.id AS segment_id, s.transcript_id, s.object_id,
                         s.start_ms, s.end_ms, s.text,
                         t.track_id, t.edition_id, e.work_id,
                         e.title AS edition_title, w.title AS work_title,
                         ts_rank(
                           to_tsvector('french', s.text),
                           plainto_tsquery('french', %s)
                         ) AS rank
                  FROM transcript_segments s
                  JOIN transcripts t ON t.id = s.transcript_id
                  JOIN editions e ON e.id = t.edition_id
                  JOIN works w ON w.id = e.work_id
                  WHERE t.status = 'ready'
                    AND e.status = 'published'
                    AND to_tsvector('french', s.text)
                        @@ plainto_tsquery('french', %s)
                    {edition_clause}
                )
                SELECT segment_id, transcript_id, object_id, start_ms, end_ms,
                       text, track_id, edition_id, work_id, edition_title,
                       work_title, rank, count(*) OVER() AS total
                FROM matched
                ORDER BY rank DESC, start_ms
                LIMIT %s OFFSET %s
                """,
                tuple(params),
            )
            return list(cur.fetchall())

    def search_editions(self, query: str, *, limit: int = 10) -> list[dict]:
        pattern = f"%{query.strip()}%"
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT e.id AS edition_id, e.work_id,
                       e.title AS edition_title, w.title AS work_title,
                       e.description
                FROM editions e
                JOIN works w ON w.id = e.work_id
                WHERE e.status = 'published'
                  AND (e.title ILIKE %s OR w.title ILIKE %s OR e.description ILIKE %s)
                ORDER BY e.title
                LIMIT %s
                """,
                (pattern, pattern, pattern, max(1, min(int(limit), 100))),
            )
            return list(cur.fetchall())

    # ------------------------------------------------------------------
    # Tracks / estimates
    # ------------------------------------------------------------------
    def list_tracks_for_asset(self, asset_id: UUID) -> list[dict]:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                """
                SELECT t.id, t.edition_id, t.position, t.title, t.start_ms,
                       t.end_ms, t.asset_id, t.status, e.work_id
                FROM tracks t
                JOIN editions e ON e.id = t.edition_id
                WHERE t.asset_id = %s
                ORDER BY t.position
                """,
                (asset_id,),
            )
            return list(cur.fetchall())

    def sum_audio_duration_ms(self, *, edition_id: UUID | None = None) -> int:
        condition = ""
        params: tuple = ()
        if edition_id is not None:
            condition = "WHERE t.edition_id = %s"
            params = (edition_id,)
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"""
                SELECT COALESCE(
                         sum(COALESCE(a.duration_ms, t.end_ms - t.start_ms)), 0
                       ) AS total
                FROM tracks t
                LEFT JOIN assets a ON a.id = t.asset_id
                {condition}
                """,
                params,
            )
            row = cur.fetchone()
            return int((row or {}).get("total") or 0)

    # ------------------------------------------------------------------
    # Jobs (outbox)
    # ------------------------------------------------------------------
    def enqueue_transcription(
        self,
        *,
        asset_id: UUID,
        storage_object_id: str,
        track_id: UUID | None = None,
        edition_id: UUID | None = None,
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            self._enqueue(
                cur,
                aggregate_type="asset",
                aggregate_id=str(asset_id),
                event_type=_EVENT_TRANSCRIPTION_REQUESTED,
                payload={
                    "asset_id": str(asset_id),
                    "storage_object_id": storage_object_id,
                    "track_id": str(track_id) if track_id else None,
                    "edition_id": str(edition_id) if edition_id else None,
                },
            )

    def claim_transcription_events(self, *, limit: int = 1) -> list[dict]:
        with self.db.transaction() as conn, conn.cursor() as cur:
            # A worker that crashed mid-job must not block the event forever.
            cur.execute(
                """
                UPDATE outbox_events
                SET status = 'pending', locked_at = NULL
                WHERE status = 'processing'
                  AND event_type = %s
                  AND locked_at < now() - interval '10 minutes'
                """,
                (_EVENT_TRANSCRIPTION_REQUESTED,),
            )
            cur.execute(
                """
                SELECT id, aggregate_type, aggregate_id, event_type, payload, attempts
                FROM outbox_events
                WHERE status = 'pending'
                  AND available_at <= now()
                  AND event_type = %s
                ORDER BY id
                LIMIT %s
                FOR UPDATE SKIP LOCKED
                """,
                (_EVENT_TRANSCRIPTION_REQUESTED, max(1, int(limit))),
            )
            rows = [dict(row) for row in cur.fetchall()]
            if rows:
                cur.execute(
                    "UPDATE outbox_events SET status = 'processing', locked_at = now() "
                    "WHERE id = ANY(%s)",
                    ([row["id"] for row in rows],),
                )
            return rows

    def finish_transcription_event(
        self, event_id: int, *, error: str = "", max_attempts: int = 3
    ) -> None:
        with self.db.transaction() as conn, conn.cursor() as cur:
            if not error:
                cur.execute(
                    "UPDATE outbox_events SET status = 'processed', "
                    "processed_at = now(), locked_at = NULL WHERE id = %s",
                    (event_id,),
                )
                return
            cur.execute(
                """
                UPDATE outbox_events SET
                  attempts = attempts + 1,
                  last_error = %s,
                  locked_at = NULL,
                  status = CASE WHEN attempts + 1 >= %s
                                THEN 'dead_letter' ELSE 'pending' END,
                  available_at = CASE WHEN attempts + 1 >= %s
                                THEN available_at
                                ELSE now() + make_interval(
                                  secs => LEAST(3600, 30 * (attempts + 1))
                                ) END
                WHERE id = %s
                """,
                (error[:500], max_attempts, max_attempts, event_id),
            )

    # ------------------------------------------------------------------
    # Chapter proposals (never applied without human review)
    # ------------------------------------------------------------------
    def create_chapter_proposals(
        self, edition_id: UUID, transcript_id: UUID | None, proposals: list[dict]
    ) -> list[dict]:
        created: list[dict] = []
        with self.db.transaction() as conn, conn.cursor() as cur:
            for proposal in proposals:
                start_ms = int(proposal.get("start_ms") or 0)
                end_ms = max(start_ms + 1, int(proposal.get("end_ms") or 0))
                cur.execute(
                    f"""
                    INSERT INTO chapter_proposals
                      (id, edition_id, transcript_id, position, title, start_ms,
                       end_ms, reason)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                    RETURNING {CHAPTER_PROPOSALS_COLUMNS}
                    """,
                    (
                        new_id(),
                        edition_id,
                        transcript_id,
                        int(proposal.get("position") or 0),
                        str(proposal.get("title") or "")[:500],
                        start_ms,
                        end_ms,
                        str(proposal.get("reason") or "")[:100],
                    ),
                )
                created.append(cur.fetchone())
        return created

    def list_chapter_proposals(
        self, edition_id: UUID, *, status: str | None = None
    ) -> list[dict]:
        condition = "AND status = %s" if status else ""
        params: tuple = (edition_id, status) if status else (edition_id,)
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {CHAPTER_PROPOSALS_COLUMNS} FROM chapter_proposals "
                f"WHERE edition_id = %s {condition} ORDER BY start_ms, position",
                params,
            )
            return list(cur.fetchall())

    def get_chapter_proposal(self, proposal_id: UUID) -> dict | None:
        with self.db.connect() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {CHAPTER_PROPOSALS_COLUMNS} FROM chapter_proposals "
                "WHERE id = %s",
                (proposal_id,),
            )
            return cur.fetchone()

    def review_chapter_proposal(
        self, proposal_id: UUID, *, decision: str, decided_by: str
    ) -> dict:
        if decision not in {"approved", "rejected"}:
            raise ValueError("decision must be 'approved' or 'rejected'")
        with self.db.transaction() as conn, conn.cursor() as cur:
            cur.execute(
                f"SELECT {CHAPTER_PROPOSALS_COLUMNS} FROM chapter_proposals "
                "WHERE id = %s FOR UPDATE",
                (proposal_id,),
            )
            proposal = cur.fetchone()
            if proposal is None:
                raise NotFoundError(
                    "chapter proposal not found", code="CHAPTER_PROPOSAL_NOT_FOUND"
                )
            if proposal["status"] != "pending":
                raise ConflictError(
                    "chapter proposal was already reviewed",
                    code="CHAPTER_PROPOSAL_ALREADY_REVIEWED",
                )
            chapter = None
            if decision == "approved":
                cur.execute(
                    "SELECT COALESCE(max(position), 0) + 1 AS next FROM chapters "
                    "WHERE edition_id = %s",
                    (proposal["edition_id"],),
                )
                position = int(cur.fetchone()["next"])
                cur.execute(
                    """
                    INSERT INTO chapters
                      (id, edition_id, position, title, start_ms, end_ms)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    RETURNING id, edition_id, position, title, start_ms, end_ms
                    """,
                    (
                        new_id(),
                        proposal["edition_id"],
                        position,
                        proposal["title"] or f"Chapitre {position}",
                        proposal["start_ms"],
                        proposal["end_ms"],
                    ),
                )
                chapter = cur.fetchone()
            cur.execute(
                f"UPDATE chapter_proposals SET status = %s, decided_by = %s, "
                f"decided_at = now() WHERE id = %s RETURNING {CHAPTER_PROPOSALS_COLUMNS}",
                (decision, decided_by, proposal_id),
            )
            reviewed = cur.fetchone()
            return {"proposal": reviewed, "chapter": chapter}
