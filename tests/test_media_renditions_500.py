"""#500 - poster selection, thumbnail sprite geometry and WebVTT index.

The pure helpers and the repository contract run without ffmpeg or S3. Actual
frame extraction is exercised by the marked ffmpeg tests when the binary is
available (see tests/test_media_worker_ffmpeg.py).
"""
import sqlite3

from api import migrations
from api.db import Repository, SCHEMA
from api.media_renditions import (
    SPRITE_INTERVAL_SECONDS,
    SPRITE_TILE_HEIGHT,
    SPRITE_TILE_WIDTH,
    build_thumbnail_vtt,
    choose_poster_time,
    parse_black_intervals,
    parse_thumbnail_vtt,
    sprite_geometry,
)


def test_parse_black_intervals_reads_blackdetect_stderr():
    stderr = (
        "[blackdetect @ 0x1] black_start:0 black_end:12.5 black_duration:12.5\n"
        "[blackdetect @ 0x1] black_start:40.2 black_end:41 black_duration:0.8\n"
    )
    assert parse_black_intervals(stderr) == [(0.0, 12.5), (40.2, 41.0)]
    assert parse_black_intervals("no black here") == []


def test_poster_never_lands_in_a_black_interval():
    # 10 % of a two-hour video is 12 minutes, far from the intro: kept as is.
    assert choose_poster_time(7200, [(0.0, 12.5)]) == 720.0
    # 10 % of a 100 s clip is 10 s, inside a black intro: move past its end.
    assert choose_poster_time(100, [(0.0, 12.5)]) == 12.55
    # A later black scene at exactly the target is skipped too.
    assert choose_poster_time(100, [(9.0, 11.0)]) == 11.05
    # No duration, no target: still never the black intro.
    assert choose_poster_time(0, []) == 0.0
    assert choose_poster_time(0, [(0.0, 4.0)]) == 4.05


def test_sprite_geometry_for_one_hour_is_360_tiles():
    geometry = sprite_geometry(3600)
    assert geometry["count"] == 360
    assert geometry["columns"] == 10
    assert geometry["rows"] == 36
    assert geometry["width"] == 1600
    assert geometry["height"] == 3240
    # A zero-length source still produces one tile, never an empty sheet.
    assert sprite_geometry(0)["count"] == 1


def test_thumbnail_vtt_is_valid_and_round_trips():
    geometry = sprite_geometry(3600)
    vtt = build_thumbnail_vtt(3600, geometry)
    assert vtt.startswith("WEBVTT\n\n")
    assert vtt.count("-->") == 360
    assert "00:00:00.000 --> 00:00:10.000" in vtt
    assert "sprite.webp#xywh=0,0,160,90" in vtt
    cues = parse_thumbnail_vtt(vtt)
    assert len(cues) == 360
    assert cues[10] == {
        "start": 100, "end": 110, "url": "sprite.webp",
        "x": 0, "y": 90, "width": SPRITE_TILE_WIDTH, "height": SPRITE_TILE_HEIGHT,
    }
    assert cues[-1]["start"] == 359 * SPRITE_INTERVAL_SECONDS
    for cue in cues:
        assert cue["x"] + cue["width"] <= geometry["width"]
        assert cue["y"] + cue["height"] <= geometry["height"]


def test_repository_media_renditions_upsert_and_delete():
    repo = Repository(":memory:")
    try:
        repo.upsert_media_rendition(
            "r1", "o1", "poster", "k/poster.webp", "image/webp",
            width=1280, duration_seconds=60.0,
        )
        first = repo.get_media_rendition("o1", "poster")
        assert first["object_key"] == "k/poster.webp"
        assert first["index_key"] is None

        # Upsert on (object_id, kind) replaces the key, never duplicates.
        repo.upsert_media_rendition(
            "r2", "o1", "sprite", "k/sprite.webp", "image/webp",
            index_key="k/thumbnails.vtt", tile_count=6, interval_seconds=10,
        )
        repo.upsert_media_rendition(
            "r3", "o1", "poster", "k/poster-2.webp", "image/webp", width=1280,
        )
        rows = repo.list_media_renditions("o1")
        assert [row["kind"] for row in rows] == ["poster", "sprite"]
        assert repo.get_media_rendition("o1", "poster")["object_key"] == "k/poster-2.webp"

        repo.delete_media_renditions("o1")
        assert repo.list_media_renditions("o1") == []
        assert repo.get_media_rendition("o1", "sprite") is None
    finally:
        repo.conn.close()


def test_migration_creates_media_renditions_on_an_existing_catalogue():
    conn = sqlite3.connect(":memory:")
    try:
        conn.executescript(SCHEMA)
        migrations.apply_migrations(conn, "sqlite")
        conn.execute("DROP TABLE media_renditions")
        conn.commit()
        migrations.apply_migrations(conn, "sqlite")
        row = conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name='media_renditions'"
        ).fetchone()
        assert row is not None
        columns = [r[1] for r in conn.execute("PRAGMA table_info(media_renditions)")]
        assert "object_key" in columns and "index_key" in columns
    finally:
        conn.close()
