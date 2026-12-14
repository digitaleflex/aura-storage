"""Readable public titles and a clean catalogue (titles, duplicates, tests)."""
from api import public_series
from api.public_catalog_rules import listable_items as _listable_items
from api.public_titles import clean_title, display_title, split_audio_name
from api.usecases.listen_dashboard import listen_dashboard


def test_titles_get_back_their_accents_and_apostrophes():
    assert split_audio_name("Les_Meditations_Guidees_Respirez.mp3") == (
        "", "Les Méditations Guidées Respirez",
    )
    assert display_title("Vol d identité les Passkeys contre-attaquent.mp3") == (
        "Vol d'identité les Passkeys contre-attaquent"
    )
    assert display_title("Cybercriminalité une industrie du service et de l IA.mp3") == (
        "Cybercriminalité une industrie du service et de l'IA"
    )
    assert clean_title("Qu il est bon de reussir") == "Qu'il est bon de réussir"


def test_typed_titles_and_english_words_are_left_alone():
    # A title that already has an accent was typed by a person: untouched.
    assert clean_title("Les Miserables, édition intégrale") == "Les Miserables, édition intégrale"
    assert clean_title("Outils to do today") == "Outils to do today"
    assert clean_title("Stratégie, les 33 lois de la guerre") == "Stratégie, les 33 lois de la guerre"
    assert clean_title("iPhone et vous") == "iPhone et vous"


def test_upload_leftovers_and_fake_authors_are_removed():
    assert split_audio_name("Audiobook - Meditations Guidees Respirez - @ebooks fr.mp3") == (
        "", "Méditations Guidées Respirez",
    )
    assert split_audio_name("Victor Hugo - Les Misérables (1).mp3") == ("Victor Hugo", "Les Misérables")
    assert split_audio_name("Réveille-toi, tu es un vrai miracle - Copie.mp3") == (
        "", "Réveille-toi, tu es un vrai miracle",
    )
    assert split_audio_name("Dr. Wayne Dyer - Le pouvoir de l'intention.mp3") == (
        "Dr. Wayne Dyer", "Le pouvoir de l'intention",
    )


def test_author_folders_fill_a_missing_author():
    assert public_series.author_for_folder("Brian Tracy - Capsules") == "Brian Tracy"
    assert public_series.author_for_folder("Napoléon Hill") == "Napoleon Hill"
    assert public_series.author_for_folder("Capsules diverses") == ""


def _item(oid, title, duration, author="", created_at="2026-01-01"):
    return {
        "id": oid, "title": title, "author": author,
        "duration_seconds": duration, "created_at": created_at,
    }


def test_catalogue_hides_test_tracks_and_duplicate_uploads():
    collections = [
        {"slug": "a", "items": [
            _item("1", "Les Méditations Guidées Respirez", 57),
            _item("2", "Comment être plus productif au travail", 277, "Brian Tracy"),
            _item("3", "Comment etre plus productif au travail", 278, "Brian Tracy", "2025-01-01"),
            _item("4", "S'aimer, c'est donner un sens", 104),
            _item("5", "S'aimer, c'est donner un sens", 193),
            _item("6", "Sans durée connue", 0),
        ]},
        # The same object curated in a second pack stays in that pack.
        {"slug": "b", "items": [_item("2", "Comment être plus productif au travail", 277, "Brian Tracy")]},
    ]
    out = _listable_items(collections)
    assert [i["id"] for i in out[0]["items"]] == ["2", "4", "5", "6"]
    assert [i["id"] for i in out[1]["items"]] == ["2"]


def test_the_copy_with_a_cover_is_the_one_listed():
    collections = [{"slug": "a", "items": [
        {**_item("1", "Sprint", 4900, "Jake Knapp"), "cover_url": "/covers/1.jpg"},
        _item("2", "Sprint", 4901, "Jake Knapp", "2026-06-01"),
    ]}]
    assert [i["id"] for i in _listable_items(collections)[0]["items"]] == ["1"]


class _Repo:
    def listening_seconds_by_day(self, user_id, since_ts):
        return []

    def list_listen_progress(self, user_id, limit=10):
        return [{
            "object_id": "o1", "position_seconds": 120.0, "updated_at": 100,
            "display_name": "Victor Hugo - Les Miserables.mp3",
            "duration_seconds": 600.0, "slug": "o1", "cover_key": "",
        }]


def test_mon_ecoute_shows_the_title_not_the_file_name():
    dash = listen_dashboard(_Repo(), user_id="u1", now=1_780_000_000, tz="Europe/Paris")
    assert dash["resume"]["title"] == "Les Misérables"
    assert dash["resume"]["author"] == "Victor Hugo"
