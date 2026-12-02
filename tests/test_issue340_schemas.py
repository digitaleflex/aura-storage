import pytest
from pydantic import ValidationError

from api.schemas import (
    ApplicationPatchIn,
    AudioClassificationEnqueueUnclassifiedIn,
    AudioClassificationReviewIn,
    BookmarkIn,
    CollectionIn,
    CollectionItemsIn,
    DuplicateScanIn,
    DuplicateScanItemIn,
    FolderIn,
    FolderPatchIn,
    ImportJobIn,
    LoginIn,
    OrphanCleanupIn,
    PartUrlsIn,
    PartnerSiteIn,
    ProgressIn,
    PublicationIn,
    ShareIn,
    SpacePatchIn,
    SubtitleIn,
    TagsIn,
    UploadIntentIn,
)


def test_publication_slug_normalized():
    m = PublicationIn(slug=" My-Slug ")
    assert m.slug == "my-slug"


def test_publication_slug_rejected():
    with pytest.raises(ValidationError):
        PublicationIn(slug="bad slug!")


def test_tags_normalized_and_deduped():
    m = TagsIn(tags=[" Rock ", "rock", "JAZZ"])
    assert m.tags == ["rock", "jazz"]


def test_collection_title_cleaned():
    m = CollectionIn(slug="my-col", title="  Hello   World  ")
    assert m.title == "Hello World"


def test_folder_name_rejects_separator():
    with pytest.raises(ValidationError):
        FolderIn(name="a/b")


def test_share_bounds():
    with pytest.raises(ValidationError):
        ShareIn(expires_in=10)
    with pytest.raises(ValidationError):
        ShareIn(max_uses=0)


def test_progress_kind_and_client_event_id():
    m = ProgressIn(object_id="00000000-0000-4000-8000-000000000001", position_seconds=1.5, kind="end", client_event_id="evt-1")
    assert m.kind == "end"
    assert m.client_event_id == "evt-1"


def test_bookmark_note_limit():
    with pytest.raises(ValidationError):
        BookmarkIn(object_id="00000000-0000-4000-8000-000000000001", position_seconds=1, note="x" * 201)


def test_application_patch_status_validation():
    with pytest.raises(ValidationError):
        ApplicationPatchIn(status="bogus")
    m = SpacePatchIn(status="disabled")
    assert m.status == "disabled"


def test_partner_site_requires_https_origin():
    with pytest.raises(ValidationError):
        PartnerSiteIn(
            name="Site",
            site_url="http://example.com",
            space_id="00000000-0000-4000-8000-000000000001",
        )


def test_schema_package_exports_and_compat_aliases():
    import api.schemas as schemas

    assert schemas.ObjectStatus.__args__  # Literal values present
    assert "UploadIntentIn" in schemas.__all__
    assert schemas.UploadIntentIn is UploadIntentIn


def test_schema_modules_import_without_cycles():
    import importlib

    for mod in (
        "api.schemas",
        "api.schemas._common",
        "api.schemas.admin",
        "api.schemas.audio",
        "api.schemas.auth",
        "api.schemas.collections",
        "api.schemas.folders",
        "api.schemas.hls",
        "api.schemas.imports",
        "api.schemas.maintenance",
        "api.schemas.objects",
        "api.schemas.portal",
        "api.schemas.shares",
        "api.schemas.transfers",
    ):
        importlib.import_module(mod)


def test_login_rejects_extra_and_bounds():
    m = LoginIn(username="u", password="p")
    assert m.username == "u"
    with pytest.raises(ValidationError):
        LoginIn(username="u", password="p", extra="x")
    with pytest.raises(ValidationError):
        LoginIn(username="", password="p")
    with pytest.raises(ValidationError):
        LoginIn(username="u", password="p" * 1025)


def test_upload_intent_and_part_urls_validation():
    m = UploadIntentIn(display_name="f.bin", size_bytes=0, content_type="application/octet-stream")
    assert m.size_bytes == 0
    assert m.folder_id is None
    with pytest.raises(ValidationError):
        UploadIntentIn(display_name="f.bin", size_bytes=-1)
    with pytest.raises(ValidationError):
        PartUrlsIn(part_numbers=[])
    with pytest.raises(ValidationError):
        PartUrlsIn(part_numbers=list(range(1, 102)))


def test_duplicate_scan_sha256_and_bounds():
    item = DuplicateScanItemIn(parentPath="/a", name="f", sizeBytes=1, sha256="a" * 64)
    assert item.sha256 == "a" * 64
    with pytest.raises(ValidationError):
        DuplicateScanItemIn(parentPath="/a", name="f", sizeBytes=1, sha256="not-hex")
    with pytest.raises(ValidationError):
        DuplicateScanIn(items=[DuplicateScanItemIn(parentPath="/a", name="f", sizeBytes=0)] * 5001)


def test_collection_items_and_patch_shapes():
    m = CollectionItemsIn(object_ids=["00000000-0000-4000-8000-000000000001"])
    assert len(m.object_ids) == 1
    with pytest.raises(ValidationError):
        CollectionItemsIn(object_ids=["00000000-0000-4000-8000-000000000001"] * 501)
    p = FolderPatchIn(name="ok")
    assert p.name == "ok"
    with pytest.raises(ValidationError):
        FolderPatchIn(name="bad/name")


def test_audio_hls_import_maintenance_schemas_validate():
    assert AudioClassificationEnqueueUnclassifiedIn(limit=1).limit == 1
    with pytest.raises(ValidationError):
        AudioClassificationEnqueueUnclassifiedIn(limit=501)
    assert AudioClassificationReviewIn(action="accept").action == "accept"
    with pytest.raises(ValidationError):
        AudioClassificationReviewIn(action="maybe")
    assert SubtitleIn(subtitle_object_id=None).subtitle_object_id is None
    with pytest.raises(ValidationError):
        SubtitleIn(subtitle_object_id="x", extra="y")
    assert ImportJobIn(total_items=1).total_items == 1
    with pytest.raises(ValidationError):
        ImportJobIn(total_items=10001)
    with pytest.raises(ValidationError):
        OrphanCleanupIn(bucket="b", keys=["k"] * 101)


def test_schema_extra_forbid_and_boundaries_representative():
    """#340 - extra fields rejected and boundaries enforced on representative schemas."""
    from api.schemas import (
        CollectionItemsIn,
        LoginIn,
        MasterModeIn,
        ObjectPatchIn,
        PartUrlsIn,
        ReplaceObjectIn,
        ShareIn,
        SubtitleIn,
        TagsIn,
        UploadIntentIn,
    )

    with pytest.raises(ValidationError):
        LoginIn(username="u", password="p", unknown="x")
    with pytest.raises(ValidationError):
        MasterModeIn(password="p", extra="x")
    with pytest.raises(ValidationError):
        UploadIntentIn(display_name="f", size_bytes=1, extra="x")
    with pytest.raises(ValidationError):
        ShareIn(expires_in=60, extra="x")
    with pytest.raises(ValidationError):
        TagsIn(tags=["ok"], extra="x")
    with pytest.raises(ValidationError):
        ObjectPatchIn(folder_id=None, extra="x")
    with pytest.raises(ValidationError):
        ReplaceObjectIn(source_object_id="00000000-0000-4000-8000-000000000001", extra="x")
    with pytest.raises(ValidationError):
        SubtitleIn(subtitle_object_id=None, extra="x")

    # Boundaries
    assert ShareIn(expires_in=60, max_uses=1).max_uses == 1
    assert ShareIn(expires_in=60 * 60 * 24 * 365, max_uses=1000).expires_in == 60 * 60 * 24 * 365
    with pytest.raises(ValidationError):
        ShareIn(expires_in=59)
    with pytest.raises(ValidationError):
        ShareIn(max_uses=1_000_001)
    assert PartUrlsIn(part_numbers=[1, 10000]).part_numbers == [1, 10000]
    assert len(PartUrlsIn(part_numbers=list(range(1, 101))).part_numbers) == 100
    with pytest.raises(ValidationError):
        PartUrlsIn(part_numbers=list(range(1, 102)))
    assert CollectionItemsIn(object_ids=[]).object_ids == []


def test_schema_canonical_field_names_and_no_alias_drift():
    """#340 - canonical field names are accepted; schemas do not rely on hidden aliases."""
    from api.schemas import LoginIn, ShareIn, UploadIntentIn

    for model in (LoginIn, ShareIn, UploadIntentIn):
        for field in model.model_fields.values():
            # No aliasing means API field names are the contract.
            assert field.alias is None
            assert field.validation_alias is None
            assert field.serialization_alias is None

    login = LoginIn.model_validate({"username": "u", "password": "p"})
    assert login.model_dump() == {"username": "u", "password": "p"}
    upload = UploadIntentIn.model_validate({"display_name": "f.bin", "size_bytes": 1})
    dumped = upload.model_dump()
    assert dumped["display_name"] == "f.bin"
    assert dumped["size_bytes"] == 1
    assert "displayName" not in dumped
