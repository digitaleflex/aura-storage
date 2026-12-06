from urllib.parse import urlencode

from api import public_book, public_classification, public_facets, public_series, public_ui


def test_classification_uses_private_folder_only_as_a_proposal_source():
    cyber = public_classification.classify_public_item(
        "Cybercriminalité et IA : rançongiciel furtif.m4a", "Podcast_cyber_substack",
    )
    assert cyber["category"] == "cybersecurite"
    assert "intelligence-artificielle" in cyber["themes"]
    assert "cybersecurite" in cyber["themes"]
    assert "Podcast_cyber_substack" not in public_classification.classification_tags(cyber)

    meditation = public_classification.classify_public_item(
        "001_Les_Meditations_Guidees_Respirez.mp3",
        "AudioBook - Méditations guidées Respirez - @Ebooks_fr",
    )
    assert meditation["category"] == "meditation"
    assert "meditation" in meditation["themes"]


def test_classification_without_match_stays_unclassified_and_adds_no_default_theme():
    unknown = public_classification.classify_public_item("Documentaire inédit.mp3", "Dossier privé")
    assert unknown["category"] is None
    assert unknown["themes"] == []
    assert unknown["needs_review"] is True
    tags = public_classification.classification_tags(unknown)
    assert tags == ["langue-fr"]
    assert all(len(tag) <= 32 and public_classification.TAG_RE.fullmatch(tag) for tag in tags)


def test_merge_preserves_private_and_manual_public_tags_unless_replacing():
    # Folder alone is only a prior: low confidence, no category written.
    weak = public_classification.classify_public_item("Un livre", "Robert Kiyosaki")
    assert weak["category"] == "finance"
    assert weak["needs_review"] is True
    # A strong title match does become a proposal.
    strong = public_classification.classify_public_item("Devenir riche en investissant", "")
    assert strong["category"] == "finance"
    assert strong["needs_review"] is False
    existing = ["interne", "categorie-roman", "theme-histoire", "langue-en"]
    assert public_classification.merge_public_tags(existing, strong) == existing

    replaced = public_classification.merge_public_tags(existing, strong, replace=True)
    assert "interne" in replaced
    assert "categorie-finance" in replaced
    assert "categorie-roman" not in replaced
    assert "theme-histoire" not in replaced
    assert "langue-en" not in replaced
    assert len(replaced) <= 20


def test_whole_words_only():
    """#476: substrings inside other words no longer trigger a topic."""
    fois = public_classification.classify_public_item("Il était une fois un leader", "")
    assert fois["category"] != "spiritualite"
    printemps = public_classification.classify_public_item("Le printemps de l'âme", "")
    assert "productivite" not in printemps["themes"]
    pouvoir = public_classification.classify_public_item("Le pouvoir du moment présent", "")
    assert pouvoir["category"] == "leadership"


def test_editorial_labels_are_used_for_categories_and_themes():
    assert public_facets.facet_label("category", "developpement") == "Développement personnel"
    assert public_facets.facet_label("theme", "intelligence-artificielle") == "Intelligence artificielle"
    assert public_facets.facet_label("category", "roman") == "Roman"


def test_category_navigation_has_icons_counts_and_preserves_other_filters():
    calls = []

    def href(**changes):
        calls.append(changes)
        return "/?" + urlencode({"q": "argent", "auteur": "Alice", **changes})

    html = public_ui.category_theme_nav(
        facet_options={
            "categories": [{"value": "finance", "label": "Finance", "count": 12}],
            "themes": [{"value": "argent", "label": "Argent", "count": 8}],
        },
        active_facets={"category": "finance"},
        href=href,
    )
    assert 'aria-label="Catégories"' in html
    assert 'aria-label="Thèmes"' in html
    assert 'class="facet-icon"' in html
    assert "<svg" in html and "Finance &amp; entrepreneuriat" in html
    assert "<small>12</small>" in html
    assert 'aria-current="page"' in html
    assert {"categorie": "finance", "page": None} in calls
    assert "q=argent" in html and "auteur=Alice" in html


def test_series_are_curated_from_folders_and_grouped_from_published_items():
    assert public_series.series_for_folder("Podcast_cyber_substack") == "Cyber substack"
    assert public_series.series_for_folder("Dossier prive") == ""
    items = [
        {"id": str(i), "title": f"Livre {i}", "series": "Robert Greene", "cover_url": None}
        for i in range(3)
    ] + [{"id": "other", "title": "Autre", "series": "", "cover_url": None}]
    shelves = public_series.group_series(items)
    assert len(shelves) == 1
    assert shelves[0]["label"] == "Robert Greene"
    assert len(shelves[0]["items"]) == 3
    duplicate = {"id": "dup", "title": "Livre 0", "series": "Robert Greene"}
    deduped = public_series.group_series(items + [duplicate])
    assert len(deduped[0]["items"]) == 3


def test_categories_group_published_items_with_real_labels():
    items = [
        {"id": str(i), "categories": ["finance"], "themes": [], "languages": [], "format": "mp3"}
        for i in range(4)
    ]
    shelves = public_series.group_categories(items)
    assert shelves[0]["label"] == "Finance & entrepreneuriat"
    assert len(shelves[0]["items"]) == 4


def test_standard_cards_use_typographic_jackets_only():
    item = {
        "id": "one", "title": "Le Grand Livre", "author": "Alice",
        "cover_url": "/covers/one.jpg",
    }
    assert "<img" not in public_ui._track_html(item)
    assert "<img" not in public_ui.hero_cover_html(item)
    assert "<img" not in public_book._cover(item)
    assert "cover-fallback" in public_ui._track_html(item)


def test_carousels_show_real_covers_only_for_curated_series():
    shelf = {
        "slug": "robert-greene", "label": "Robert Greene",
        "items": [{
            "id": "one", "title": "Stratégie", "author": "Robert Greene",
            "cover_url": "/covers/one.jpg", "series": "Robert Greene",
            "categories": ["leadership"], "themes": [], "languages": [],
            "format": "mp3",
        }],
    }
    uniform = public_ui.carousel_shelf(shelf)
    series = public_ui.carousel_shelf(shelf, use_covers=True)
    for html in (uniform, series):
        assert 'class="carousel-track"' in html
        assert 'data-carousel="carousel-robert-greene"' in html
        assert 'href="/livre/one"' in html
        assert 'aria-label="Faire défiler Robert Greene vers la droite"' in html
    assert "<img" not in uniform
    # A cover key alone is not enough: real art needs the editorial flag.
    assert "<img" not in series
    curated = dict(shelf)
    curated["items"] = [dict(shelf["items"][0], emblematic_cover=True)]
    assert "/covers/one.jpg" in public_ui.carousel_shelf(curated, use_covers=True)


def test_anonymous_landing_renders_the_shared_category_navigation():
    item = {
        "id": "one", "display_name": "Alice - Finance.mp3", "title": "Finance",
        "author": "Alice", "duration_seconds": 600, "cover_url": None,
        "categories": ["finance"], "themes": ["argent"], "languages": ["fr"],
        "format": "mp3",
    }
    html = public_book.landing_page(
        [{"slug": "all", "title": "Tous", "items": [item]}],
        query="argent", active_author="Alice",
        facet_options=public_facets.catalog_facets([{"slug": "all", "items": [item]}]),
        active_facets={"category": "finance"},
    )
    assert 'aria-label="Catégories"' in html
    assert 'class="facet-icon"' in html
    assert "Finance &amp; entrepreneuriat" in html
    assert "categorie=finance" in html and "q=argent" in html and "auteur=Alice" in html
    assert 'class="carousel-shelf"' in html and 'class="carousel-track"' in html
    assert "carousel.js" in html


CLASSIFICATION_CASES = [
    # (titre, dossier, catégorie attendue, thème attendu, thème interdit)
    ("Cybercriminalité et IA : rançongiciel furtif", "Podcast_cyber_substack", "cybersecurite", "intelligence-artificielle", None),
    ("Les Méditations guidées : respirez", "", "meditation", "meditation", None),
    ("Finance personnelle : sortir des dettes", "", "finance", None, None),
    ("Devenir riche en investissant", "", "finance", None, None),
    ("Le pouvoir du moment présent", "", "leadership", None, None),
    ("Il était une fois un leader", "", None, None, "spiritualite"),
    ("Le printemps de l'âme", "", None, None, "productivite"),
    ("ÉMOTIONS NÉGATIVES : apprivoiser le stress", "", "psychologie", "stress", None),
    ("La confiance en soi des enfants", "", "psychologie", "confiance-en-soi", None),
    ("Philosopher avec Spinoza", "", "litterature", "philosophie", None),
    ("Histoire de l'humanité, tome 2", "", "litterature", "histoire", None),
    ("Guerre et stratégie", "", "leadership", "strategie", None),
    ("Les lois de la persuasion", "", "leadership", "influence", None),
    ("Charisme : convaincre sans manipuler", "", "leadership", "influence", None),
    ("Le mariage heureux", "", "psychologie", "relations", None),
    ("Blessures de l'enfance", "", "psychologie", "psychologie", None),
    ("Karma et réincarnation", "", "spiritualite", "spiritualite", None),
    ("L'éveil spirituel", "", "spiritualite", "spiritualite", None),
    ("Vibration de l'univers", "", "spiritualite", "spiritualite", None),
    ("La lumière intérieure", "", "spiritualite", "spiritualite", None),
    ("Le subconscient explique tout", "", "spiritualite", "confiance-en-soi", None),
    ("Méditez 10 minutes par jour", "", "meditation", "meditation", None),
    ("Respirez mieux", "", "meditation", "meditation", None),
    ("Podcast cyber : identité numérique", "", "cybersecurite", "cybersecurite", None),
    ("Rançongiciel : comment réagir", "", "cybersecurite", "cybersecurite", None),
    ("Piratage éthique", "", "cybersecurite", "cybersecurite", None),
    ("Passkeys et sécurité", "", "cybersecurite", "cybersecurite", None),
    ("Intelligence artificielle pour tous", "", None, "intelligence-artificielle", None),
    ("Numérique responsable", "", None, "intelligence-artificielle", None),
    ("Le Tao Te King", "", "litterature", "philosophie", None),
    ("La Divine Comédie", "", "litterature", "histoire", None),
    ("Culture générale en 100 questions", "", "litterature", "culture-generale", None),
    ("Argent : les bases", "", "finance", "argent", None),
    ("Millionnaire malgré moi", "", "finance", "argent", None),
    ("Cashflow quadrant", "", "finance", "argent", None),
    ("Entrepreneuriat au quotidien", "", "finance", None, None),
    ("Gestion du temps pour parents", "", None, "productivite", None),
    ("Objectifs : la méthode simple", "", "leadership", "productivite", None),
    ("Sprint de 5 jours", "", None, "productivite", None),
    ("Relations apaisées", "", None, "relations", None),
    ("LES SECRETS DU SUCCÈS, PARTIE 1-2", "", "spiritualite", "motivation", None),
]


def test_classification_table_of_forty_titles():
    """#476: whole words, accents, caps, digits and series titles."""
    assert len(CLASSIFICATION_CASES) >= 40
    for title, folder, category, theme, forbidden in CLASSIFICATION_CASES:
        result = public_classification.classify_public_item(title, folder)
        assert result["category"] == category, (title, result)
        if theme:
            assert theme in result["themes"], (title, result)
        if forbidden:
            assert forbidden not in result["themes"], (title, result)
        assert all(len(tag) <= 32 for tag in public_classification.classification_tags(result))
