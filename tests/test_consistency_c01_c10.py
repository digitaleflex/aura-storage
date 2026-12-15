"""C-01..C-10 — cohérence distribuée / reprise (#333).

Ces tests complètent le mapping de `docs/architecture/distributed-consistency.md`.
Ils couvrent les scénarios faisables avec les harness offline existants (SQLite
en mémoire, S3 stubé, TestClient/FastAPI, workers pilotés directement). Les cas
déjà couverts ailleurs restent en `skip` avec pointeur explicite.
"""

from __future__ import annotations

import hashlib
import os
import time
import uuid

import pytest

# Environnement minimal pour importer l'app en mode test offline, cohérent avec
# les autres tests du dépôt. Aucun endpoint externe n'est requis.
os.environ.setdefault("AURA_API_ADMIN_PASSWORD", "test-admin-password")
os.environ.setdefault("AURA_S3_ACCESS_KEY", "testaccess12345678")
os.environ.setdefault("AURA_S3_SECRET_KEY", "testsecret45678901234567890123456789")
os.environ.setdefault("AURA_S3_ENDPOINT", "https://127.0.0.1:9")
os.environ.setdefault("AURA_API_DB", ":memory:")
os.environ.setdefault("AURA_COOKIE_SECURE", "0")
os.environ.setdefault("AURA_AUDIT_LOG", "/tmp/opencode/aura-test-audit-c01-c10.jsonl")

from fastapi.testclient import TestClient  # noqa: E402

import api.main as main
from api import s3clients  # noqa: E402  # noqa: E402
from api import authz, lifecycle  # noqa: E402
from api.verifier import verify_one  # noqa: E402


class FakeBody:
    def __init__(self, data: bytes):
        self.data = data

    def iter_chunks(self, chunk_size=1024 * 1024):
        for i in range(0, len(self.data), chunk_size):
            yield self.data[i:i + chunk_size]


class DummyS3:
    """Stub S3 minimal pour commits/aborts offline."""

    def __init__(self, data: bytes | None = None, *, declared_size=None,
                 head_error: Exception | None = None, get_error: Exception | None = None,
                 fail_delete: bool = False):
        self.data = b"" if data is None else data
        self.declared_size = len(self.data) if declared_size is None else declared_size
        self.head_error = head_error
        self.get_error = get_error
        self.fail_delete = fail_delete
        self.deleted: list[tuple[str, str]] = []
        self.multipart_aborted: list[tuple[str, str, str]] = []

    def head_object(self, Bucket, Key, **kwargs):
        if self.head_error is not None:
            raise self.head_error
        return {
            "ContentLength": self.declared_size,
            "ContentType": "application/octet-stream",
            "ServerSideEncryption": "AES256",
            "ETag": '"etag"',
        }

    def get_object(self, Bucket, Key, **kwargs):
        if self.get_error is not None:
            raise self.get_error
        return {"Body": FakeBody(self.data)}

    def delete_object(self, Bucket, Key, **kwargs):
        if self.fail_delete:
            raise RuntimeError("storage down")
        self.deleted.append((Bucket, Key))

    def abort_multipart_upload(self, Bucket, Key, UploadId, **kwargs):
        self.multipart_aborted.append((Bucket, Key, UploadId))

    def list_objects_v2(self, **kwargs):
        return {"Contents": []}

    def copy_object(self, CopySource, Bucket, Key, **kwargs):
        src_key = CopySource.get("Key") if isinstance(CopySource, dict) else None
        if src_key is None:
            raise KeyError(src_key)
        # Offline stub: copy is a no-op for bytes unless caller preloaded.
        return {"CopyObjectResult": {"ETag": '"copied"'}}


@pytest.fixture(autouse=True)
def _reset_limiters():
    main.reset_login_attempts()
    authz.reset_m2m_attempts()
    yield
    main.reset_login_attempts()
    authz.reset_m2m_attempts()


def _admin():
    c = TestClient(main.app)
    r = c.post("/api/v1/login", json={
        "username": "admin", "password": os.environ["AURA_API_ADMIN_PASSWORD"],
    })
    assert r.status_code == 200, r.text
    return c, {"X-CSRF-Token": r.json()["csrf_token"]}


def _intent(c, headers, *, name="file.bin", size_bytes=1, content_type="application/octet-stream", idem=None):
    body = {"display_name": name, "size_bytes": size_bytes, "content_type": content_type}
    hdrs = dict(headers)
    if idem is not None:
        hdrs["Idempotency-Key"] = idem
    return c.post("/api/v1/objects/upload-intents", json=body, headers=hdrs)


def _row(oid):
    return main.repo.get_object(oid, space_id=main.repo.default_scope()[1])


def _backdate_intent(oid, seconds):
    expired = int(time.time()) - seconds
    if main.repo.dialect == "sqlite":
        conn = main.repo.conn
        conn.execute("UPDATE objects SET intent_expires_at = ? WHERE id = ?", (expired, oid))
        conn.commit()
    else:  # pragma: no cover - suite offline SQLite par défaut
        main.repo._run("UPDATE objects SET intent_expires_at = %s WHERE id = %s", (expired, oid))


def _backdate_terminal(oid, seconds_ago):
    ts = int(time.time()) - seconds_ago
    if main.repo.dialect == "sqlite":
        conn = main.repo.conn
        conn.execute(
            "UPDATE objects SET terminal_since = ?, updated_at = ? WHERE id = ?",
            (ts, ts, oid),
        )
        conn.commit()
    else:  # pragma: no cover
        main.repo._run(
            "UPDATE objects SET terminal_since = %s, updated_at = %s WHERE id = %s",
            (ts, ts, oid),
        )


@pytest.mark.skip(reason="C-01: couvert par tests/test_transfer_engine.py::test_concurrent_commits_converge_to_one_available_object")
def test_c01_concurrent_commits_single_available() -> None:
    """Deux commits concurrents même intent -> un résultat available cohérent, pas de double publication."""


@pytest.mark.skip(reason="C-02: couvert par tests/test_reconciler.py::test_sweep_cas_never_deletes_bytes_of_a_concurrently_committed_object")
def test_c02_commit_vs_reconcile_pending_cas() -> None:
    """Commit vs reconcile_pending: jamais de suppression des bytes d'un commit gagné; CAS reconcile échoue."""


def test_c03_abort_then_commit_after_grace(monkeypatch):
    """C-03: abort puis commit après grace -> refus terminal, jamais available."""
    monkeypatch.setattr(s3clients, "s3ops", DummyS3(b"x"))
    c, headers = _admin()
    oid = _intent(c, headers, name="c03.bin", size_bytes=1).json()["id"]

    aborted = c.post(f"/api/v1/objects/{oid}/abort", headers=headers)
    assert aborted.status_code == 200, aborted.text
    assert aborted.json()["status"] == "aborted"

    _backdate_intent(oid, main.settings.intent_ttl + main.settings.intent_grace_s + 120)

    committed = c.post(f"/api/v1/objects/{oid}/commit", headers=headers)
    assert committed.status_code == 409, committed.text
    row = _row(oid)
    assert row is not None
    assert row["status"] == "aborted"
    assert row["status"] != "available"


def test_c04_idempotency_key_replay_pending_then_available(monkeypatch):
    """C-04: replay Idempotency-Key pending puis après available -> même objet, pas de doublon."""
    data = b"c04-payload"
    monkeypatch.setattr(s3clients, "s3ops", DummyS3(data))
    c, headers = _admin()
    key = f"c04-{uuid.uuid4().hex}"

    first = _intent(c, headers, name="c04.bin", size_bytes=len(data), idem=key)
    assert first.status_code == 200, first.text
    first_body = first.json()
    assert first_body["idempotent_replay"] is False
    oid = first_body["id"]

    replay_pending = _intent(c, headers, name="c04.bin", size_bytes=len(data), idem=key)
    assert replay_pending.status_code == 200, replay_pending.text
    assert replay_pending.json()["id"] == oid
    assert replay_pending.json()["idempotent_replay"] is True

    committed = c.post(f"/api/v1/objects/{oid}/commit", headers=headers)
    assert committed.status_code == 200, committed.text
    assert committed.json()["status"] == "available"

    replay_available = _intent(c, headers, name="c04.bin", size_bytes=len(data), idem=key)
    assert replay_available.status_code == 200, replay_available.text
    body = replay_available.json()
    assert body["id"] == oid
    assert body["status"] == "available"
    assert body["idempotent_replay"] is True
    assert body.get("upload_url") is None

    rows = [o for o in c.get("/api/v1/objects").json().get("items", []) if o["id"] == oid]
    assert len(rows) == 1


def test_c05_crash_between_mark_available_and_transfer_journal(monkeypatch):
    """C-05: faute journal après commit DB -> objet available, journal absent toléré.

    Simule une panne au bord best-effort: `record_transfer_record` lève une
    exception après que `mark_available` a commité l'état `available`. Le
    comportement attendu/documenté est: la publication reste valide; l'absence de
    journal de transfert est tolérée (best-effort) et ne doit pas annuler
    l'available.
    """
    data = b"c05-journal-boundary"
    monkeypatch.setattr(s3clients, "s3ops", DummyS3(data))
    c, headers = _admin()
    oid = _intent(c, headers, name="c05.bin", size_bytes=len(data)).json()["id"]

    real = main.repo.__class__.record_transfer_record

    def boom(self, oid, status, *args, **kwargs):
        if status == "available":
            raise RuntimeError("simulated crash after mark_available")
        return real(self, oid, status, *args, **kwargs)

    monkeypatch.setattr(main.repo.__class__, "record_transfer_record", boom)
    committed = c.post(f"/api/v1/objects/{oid}/commit", headers=headers)
    assert committed.status_code == 200, committed.text
    assert committed.json()["status"] == "available"

    row = _row(oid)
    assert row is not None
    assert row["status"] == "available"
    assert row["checksum_sha256"] == hashlib.sha256(data).hexdigest()

    # Journal absent/toléré: aucun transfer_record pour cet objet.
    if main.repo.dialect == "sqlite":
        rec = main.repo.conn.execute(
            "SELECT 1 FROM transfer_records WHERE object_id = ?", (oid,)
        ).fetchone()
    else:  # pragma: no cover
        rec = main.repo._one(
            "SELECT 1 FROM transfer_records WHERE object_id = %s", (oid,)
        )
    assert rec is None


@pytest.mark.skip(reason="C-06: couvert par tests/test_two_phase_purge.py::test_a_crash_between_bytes_and_row_is_finished_by_the_sweep")
def test_c06_crash_after_purge_delete_before_row_delete() -> None:
    """Crash après delete S3 pendant purge avant delete row -> row purging récupérée par resume_purges."""


def test_c07_verifier_lease_prevents_double_claim(monkeypatch):
    """C-07: lease de vérification - un seul worker actif, reprise après expiration."""
    data = os.urandom(3000)
    monkeypatch.setattr(main.settings, "verify_async_threshold_bytes", 1000)
    monkeypatch.setattr(main.settings, "commit_chunk_bytes", 500)
    monkeypatch.setattr(main.settings, "verify_heartbeat_bytes", 1000)
    s3 = DummyS3(data)
    monkeypatch.setattr(s3clients, "s3ops", s3)
    c, headers = _admin()
    oid = _intent(c, headers, name="c07.bin", size_bytes=len(data)).json()["id"]

    r = c.post(f"/api/v1/objects/{oid}/commit", headers=headers)
    assert r.status_code == 202, r.text
    assert r.json()["status"] == "verifying"

    now = int(time.time())
    first = main.repo.claim_verification(now, now + 300)
    assert first is not None
    assert first["id"] == oid

    # Pendant le lease actif, aucun autre worker ne peut prendre l'objet.
    second = main.repo.claim_verification(now + 10, now + 310)
    assert second is None

    # Après expiration du lease, un worker peut reprendre et terminer.
    result = verify_one(main.repo, s3, main.settings, now=lambda: now + 301)
    assert result == "available"
    row = _row(oid)
    assert row is not None
    assert row["status"] == "available"
    assert row["checksum_sha256"] == hashlib.sha256(data).hexdigest()


@pytest.mark.skip(reason="C-08: couvert par tests/test_scrubber.py::test_silently_corrupted_bytes_are_reported_and_hidden et tests/test_m06_isolation_matrix.py::test_m06_reverify_*")
def test_c08_scrub_mismatch_then_download_refused() -> None:
    """Scrub mismatch puis tentative download -> objet suspect, download refusé."""


def test_c09_replacement_crash_after_archive_copy_before_swap(monkeypatch):
    """C-09: crash injecté après archive copy avant swap CAS replacement.

    Le hook de test `replacement_after_archive_before_swap_hook` lève après que
    l'archive du head (copy S3 + revision row) est assurée, avant le swap CAS.
    Vérifie: head target intact, archive présente, intent encore présent. Puis
    replay commit sans hook -> convergence cohérente, pas de perte du head.
    """
    import api.usecases.object_commit as oc_uc

    old_data = b"old-c09-head"
    new_data = b"new-c09-replacement"
    c, headers = _admin()

    me = main.repo.get_user_by_name("admin")
    space_id = me["space_id"]
    target_id = main.repo.new_id()
    now = main.repo.now()
    old_key = f"aura/{space_id}/seed/{target_id}"
    old_digest = hashlib.sha256(old_data).hexdigest()
    if main.repo.dialect == "sqlite":
        main.repo.conn.execute(
            "INSERT INTO objects (id, bucket, object_key, display_name, content_type, "
            "owner_id, space_id, status, size_bytes, checksum_sha256, expected_size_bytes, "
            "version, revision_count, created_at, updated_at) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, 'available', ?, ?, ?, 1, 0, ?, ?)",
            (target_id, "aura", old_key, "c09.bin", "application/octet-stream",
             me["id"], space_id, len(old_data), old_digest, len(old_data), now, now),
        )
        main.repo.conn.commit()
    else:  # pragma: no cover
        main.repo._run(
            "INSERT INTO objects (id, bucket, object_key, display_name, content_type, "
            "owner_id, space_id, status, size_bytes, checksum_sha256, expected_size_bytes, "
            "version, revision_count, created_at, updated_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, 'available', %s, %s, %s, 1, 0, %s, %s)",
            (target_id, "aura", old_key, "c09.bin", "application/octet-stream",
             me["id"], space_id, len(old_data), old_digest, len(old_data), now, now),
        )

    r = c.post(f"/api/v1/objects/{target_id}/replace-intents", json={
        "display_name": "c09-replaced.bin",
        "content_type": "application/octet-stream",
        "size_bytes": len(new_data),
    }, headers=headers)
    assert r.status_code == 200, r.text
    intent_id = r.json()["id"]
    intent_row = main.repo.get_object(intent_id, space_id=space_id)
    assert intent_row is not None
    intent_key = intent_row["object_key"]

    class DictS3:
        def __init__(self, objects):
            self.objects = dict(objects)
            self.copies: list[tuple[str, str]] = []
            self.deleted: list[tuple[str, str]] = []

        def head_object(self, Bucket, Key, **kwargs):
            data = self.objects[Key]
            return {
                "ContentLength": len(data), "ContentType": "application/octet-stream",
                "ServerSideEncryption": "AES256", "ETag": '"etag"',
            }

        def get_object(self, Bucket, Key, **kwargs):
            return {"Body": FakeBody(self.objects[Key])}

        def delete_object(self, Bucket, Key, **kwargs):
            self.deleted.append((Bucket, Key))
            self.objects.pop(Key, None)

        def copy_object(self, CopySource, Bucket, Key, **kwargs):
            src_key = CopySource.get("Key") if isinstance(CopySource, dict) else None
            if src_key is None or src_key not in self.objects:
                raise KeyError(src_key)
            self.objects[Key] = self.objects[src_key]
            self.copies.append((src_key, Key))
            return {"CopyObjectResult": {"ETag": '"copied"'}}

    s3 = DictS3({old_key: old_data, intent_key: new_data})
    monkeypatch.setattr(s3clients, "s3ops", s3)

    calls: list[dict] = []

    def crash_hook(*, intent, target, archive_rid, archive_no):
        calls.append({"intent": intent["id"], "target": target["id"], "archive_rid": archive_rid})
        raise RuntimeError("simulated crash after archive copy before swap")

    monkeypatch.setattr(oc_uc, "replacement_after_archive_before_swap_hook", crash_hook)

    with pytest.raises(RuntimeError, match="simulated crash after archive copy before swap"):
        c.post(f"/api/v1/objects/{intent_id}/commit", headers=headers)

    assert len(calls) == 1

    # Head target intact, swap not performed.
    target = main.repo.get_object(target_id, space_id=space_id)
    assert target is not None
    assert target["status"] == "available"
    assert target["object_key"] == old_key
    assert target["checksum_sha256"] == old_digest
    assert int(target["size_bytes"]) == len(old_data)

    # Intent still present; archive revision exists (copy+row happened before crash).
    assert main.repo.get_object(intent_id, space_id=space_id) is not None
    revs = main.repo.list_revisions(target_id)
    assert any(r["checksum_sha256"] == old_digest and int(r["size_bytes"]) == len(old_data) for r in revs)
    assert len(s3.copies) >= 1

    # Replay without hook -> convergence cohérente, pas de perte du head.
    monkeypatch.setattr(oc_uc, "replacement_after_archive_before_swap_hook", None)
    r2 = c.post(f"/api/v1/objects/{intent_id}/commit", headers=headers)
    assert r2.status_code == 200, r2.text
    body = r2.json()
    assert body["id"] == target_id
    assert body["status"] == "available"
    assert body["checksum_sha256"] == hashlib.sha256(new_data).hexdigest()
    assert int(body["size_bytes"]) == len(new_data)

    target2 = main.repo.get_object(target_id, space_id=space_id)
    assert target2["object_key"] == intent_key
    assert target2["checksum_sha256"] == hashlib.sha256(new_data).hexdigest()
    assert main.repo.get_object(intent_id, space_id=space_id) is None
    revs2 = main.repo.list_revisions(target_id)
    assert any(r["checksum_sha256"] == old_digest for r in revs2)


def test_c10_abort_with_s3_delete_failure_orphan_cleanup(monkeypatch):
    """C-10: abort avec delete S3 en échec -> bytes nettoyés après rétention par reconcile_terminal."""
    data = b"c10-orphan"
    s3 = DummyS3(data, fail_delete=True)
    monkeypatch.setattr(s3clients, "s3ops", s3)
    c, headers = _admin()
    oid = _intent(c, headers, name="c10.bin", size_bytes=len(data)).json()["id"]

    aborted = c.post(f"/api/v1/objects/{oid}/abort", headers=headers)
    assert aborted.status_code == 200, aborted.text
    assert aborted.json()["status"] == "aborted"

    row = _row(oid)
    assert row is not None
    assert row["status"] == "aborted"

    recs = c.get("/api/v1/transfers").json().get("items", [])
    assert any(r.get("object_id") == oid and r.get("status") == "aborted" for r in recs)

    # La suppression S3 a échoué: aucun delete effectif enregistré.
    assert s3.deleted == []

    # Avant la fenêtre de rétention, reconcile_terminal ne doit pas supprimer.
    early = lifecycle.reconcile_terminal(main.repo, s3, retention_s=7 * 24 * 3600, limit=500)
    assert early["cleaned"] == 0 or _row(oid) is not None

    # Simule le passage de la rétention: l'abort est ancien, le sweep doit
    # retenter le delete et supprimer la row catalogue uniquement après succès.
    _backdate_terminal(oid, 8 * 24 * 3600)
    s3.fail_delete = False
    out = lifecycle.reconcile_terminal(main.repo, s3, retention_s=7 * 24 * 3600, limit=500)

    assert out["storage_failures"] == 0
    assert out["cleaned"] >= 1
    assert any(key.endswith(oid) or bucket == row["bucket"] for bucket, key in s3.deleted)
    assert _row(oid) is None
