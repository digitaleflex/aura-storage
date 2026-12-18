"""Server studio renderer: 16 models, exact palettes, deterministic JPEGs."""
import io

from PIL import Image

from api import cover_studio

EXPECTED_MODEL_IDS = [
    "m1-blood-kingdom",
    "m2-unfelt",
    "m3-prison",
    "m4-if-you-knew",
    "m5-devils-sons",
    "m6-five-kisses",
    "m7-betrayal",
    "m8-platre",
    "m9-cri-du-corps",
    "m10-audible-original",
    "m11-subtle-art",
    "m12-we-need-to-talk",
    "m13-podcast-studio",
    "m14-manipulation",
    "m15-horror-spiral",
    "m16-magenta-brush",
]

# Transcribed in full from coverStudio.ts PALETTES (hex values exact).
EXPECTED_PALETTES = [
    ("blood-red", "#B91C1C", "#0B0B0D", "#FFFFFF", "#0B0B0D", "#FCA5A5",
     "rgba(255, 255, 255, 0.35)"),
    ("obsidian-crimson", "#0B0B0D", "#DC2626", "#FFFFFF", "#DC2626", "#E5E5E5",
     "rgba(220, 38, 38, 0.55)"),
    ("emerald-pure", "#046A4E", "#02261C", "#FFFFFF", "#FACC15", "#A7F3D0",
     "rgba(250, 204, 21, 0.45)"),
    ("midnight-blue", "#0F1E4A", "#060C1F", "#FFFFFF", "#38BDF8", "#BAE6FD",
     "rgba(56, 189, 248, 0.4)"),
    ("royal-violet", "#4C1D95", "#210945", "#FFFFFF", "#FDE047", "#DDD6FE",
     "rgba(253, 224, 71, 0.45)"),
    ("solar-yellow", "#FACC15", "#111111", "#111111", "#DC2626", "#27272A",
     "rgba(17, 17, 17, 0.35)"),
    ("ivory-red", "#EFECE6", "#18181B", "#18181B", "#B91C1C", "#71717A",
     "rgba(185, 28, 28, 0.35)"),
    ("turquoise-gold", "#149E9E", "#0B4F4F", "#FAF5E4", "#F59E0B", "#CCFBF1",
     "rgba(245, 158, 11, 0.45)"),
    ("emerald-black", "#101012", "#059669", "#FFFFFF", "#10B981", "#D1FAE5",
     "rgba(16, 185, 129, 0.45)"),
    ("cobalt-yellow", "#1D4ED8", "#0F172A", "#FFFFFF", "#FACC15", "#DBEAFE",
     "rgba(250, 204, 21, 0.45)"),
]


def _assert_jpeg(jpeg: bytes) -> None:
    assert jpeg.startswith(b"\xff\xd8")
    assert len(jpeg) > 1024
    with Image.open(io.BytesIO(jpeg)) as image:
        assert image.format == "JPEG"
        assert image.size == (600, 600)


def test_model_ids_in_ts_order():
    assert [tpl.id for tpl in cover_studio.TEMPLATES] == EXPECTED_MODEL_IDS
    assert list(cover_studio.MODEL_IDS) == EXPECTED_MODEL_IDS


def test_palettes_hex_are_exact():
    actual = [
        (p.id, p.bg, p.panel, p.text, p.accent, p.highlight, p.border)
        for p in cover_studio.PALETTES
    ]
    assert actual == EXPECTED_PALETTES


def test_every_model_renders_a_600x600_jpeg():
    for template_id in EXPECTED_MODEL_IDS:
        jpeg = cover_studio.render_cover(
            "Les mystères de la forêt interdite", "Alice Écrivain",
            template_id=template_id,
        )
        assert jpeg, template_id
        _assert_jpeg(jpeg)


def test_render_cover_is_deterministic_and_stable_per_book():
    first = cover_studio.render_cover("Le Grand Livre", "Alice Écrivain")
    assert first == cover_studio.render_cover("Le Grand Livre", "Alice Écrivain")
    # Normalisation (case, spacing, accents) keeps the same model choice.
    assert (cover_studio.choose_template("Le Grand Livre", "Alice Écrivain").id
            == cover_studio.choose_template("le  grand livre", "alice ecrivain").id)


def test_empty_and_long_titles_do_not_crash():
    _assert_jpeg(cover_studio.render_cover(""))
    _assert_jpeg(cover_studio.render_cover("   ", ""))
    long_title = (
        "Une histoire très très longue avec des mots qui ne finissent jamais "
        "et encore davantage de texte pour dépasser très largement la jaquette"
    )
    _assert_jpeg(cover_studio.render_cover(long_title, "Un auteur patient"))
    single_long_word = "Antidisestablishmentarianisme" * 2
    _assert_jpeg(cover_studio.render_cover(single_long_word, "Alice Écrivain"))


def test_missing_author_still_renders():
    _assert_jpeg(cover_studio.render_cover("Les mystères de la forêt"))
    _assert_jpeg(cover_studio.render_cover("Les mystères de la forêt", ""))


def test_typeset_words_keeps_colour_on_the_right_word():
    text = (0, 0, 0)
    accent = (255, 0, 0)
    words = [
        cover_studio.Word("La", text),
        cover_studio.Word("nuit", text),
        cover_studio.Word(":", text),
        cover_studio.Word("tome", accent),
        cover_studio.Word("2", text),
    ]

    tokens = cover_studio._typeset_words(words, "none")

    # Same tokenisation as the wrapper: French punctuation stays glued.
    joined = " ".join(word.text for word in words)
    assert [token.text for token in tokens] == [
        token for token in cover_studio._typeset(joined).split(" ") if token
    ]
    assert [token.text for token in tokens] == ["La", "nuit\u00a0:", "tome", "2"]
    # The accent stays on "tome" instead of sliding onto the next token.
    assert [token.color for token in tokens] == [text, text, accent, text]


def test_unknown_template_yields_no_artwork():
    assert cover_studio.render_cover("Titre", "Auteur", template_id="nope") == b""


def test_emoji_and_cjk_titles_do_not_crash():
    _assert_jpeg(cover_studio.render_cover("日本語のタイトル", "著者"))
    _assert_jpeg(cover_studio.render_cover("Emoji 🎧📚 test", "Auteur 🎤"))
