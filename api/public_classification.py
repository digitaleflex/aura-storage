"""Editorial classification for the public audiobook catalogue.

The catalogue stores public facets as reserved object tags.  This module keeps
the taxonomy and the deterministic proposal logic in one place so the one-off
backfill and future publications use the same rules.  A proposal never replaces
an existing editorial classification unless the caller explicitly asks for it.
"""
from __future__ import annotations

import re
import unicodedata

CATEGORY_LABELS = {
    "developpement": "Développement personnel",
    "finance": "Finance & entrepreneuriat",
    "leadership": "Leadership & productivité",
    "psychologie": "Psychologie & relations",
    "spiritualite": "Spiritualité & bien-être",
    "cybersecurite": "Cybersécurité & technologie",
    "litterature": "Littérature & philosophie",
    "meditation": "Méditation & audio guidé",
}

# Editorial grouping used when many category chips are shown at once (the
# preferences form). Purely a display order: filters keep the flat list.
CATEGORY_GROUPS = (
    ("Se développer", ("developpement", "leadership", "finance")),
    ("Comprendre", ("psychologie", "litterature", "cybersecurite")),
    ("S’apaiser", ("spiritualite", "meditation")),
)


def grouped_categories() -> list[tuple[str, list[tuple[str, str]]]]:
    """``[(group label, [(slug, label), ...]), ...]`` covering every category."""
    seen: set[str] = set()
    groups: list[tuple[str, list[tuple[str, str]]]] = []
    for label, slugs in CATEGORY_GROUPS:
        rows = [(slug, CATEGORY_LABELS[slug]) for slug in slugs if slug in CATEGORY_LABELS]
        seen.update(slug for slug, _ in rows)
        if rows:
            groups.append((label, rows))
    rest = sorted((slug, label) for slug, label in CATEGORY_LABELS.items() if slug not in seen)
    if rest:
        groups.append(("Autres", rest))
    return groups


CATEGORY_ICONS = {
    "developpement": "sprout",
    "finance": "chart",
    "leadership": "compass",
    "psychologie": "heart",
    "spiritualite": "sun",
    "cybersecurite": "shield",
    "litterature": "book",
    "meditation": "lotus",
}

THEME_LABELS = {
    "argent": "Argent",
    "bien-etre": "Bien-être",
    "communication": "Communication",
    "confiance-en-soi": "Confiance en soi",
    "criminalite": "Criminalité",
    "culture-generale": "Culture générale",
    "cybersecurite": "Cybersécurité",
    "emotions": "Émotions",
    "entrepreneuriat": "Entrepreneuriat",
    "histoire": "Histoire",
    "influence": "Influence",
    "intelligence-artificielle": "Intelligence artificielle",
    "leadership": "Leadership",
    "meditation": "Méditation",
    "memoire": "Mémoire",
    "motivation": "Motivation",
    "philosophie": "Philosophie",
    "productivite": "Productivité",
    "psychologie": "Psychologie",
    "relations": "Relations",
    "spiritualite": "Spiritualité",
    "strategie": "Stratégie",
    "stress": "Stress",
}

# Folder names are only a proposal source.  They remain private and are never
# exposed as public labels.
FOLDER_CATEGORIES = {
    "audiobook - meditations guidees respirez - @ebooks_fr": "meditation",
    "podcast cyber substack": "cybersecurite",
    "brian tracy": "leadership",
    "brian tracy - capsules": "leadership",
    "robert greene": "leadership",
    "stephen covey": "leadership",
    "john c. maxwell": "leadership",
    "jake knapp": "leadership",
    "tim ferriss": "leadership",
    "francois aelion": "leadership",
    "jean riviere": "leadership",
    "nicholas boothman": "leadership",
    "robert kiyosaki": "finance",
    "david demaire": "finance",
    "dale carnegie": "psychologie",
    "gary chapman": "psychologie",
    "don miguel ruiz": "psychologie",
    "joan garriga": "psychologie",
    "lise bourbeau": "psychologie",
    "james lee king": "psychologie",
    "yvan castanou": "psychologie",
    "s'aimer, c'est donner un sens": "psychologie",
    "matthieu ricard": "meditation",
    "doreen virtue": "spiritualite",
    "florence scovel shinn": "spiritualite",
    "neale donald walsch": "spiritualite",
    "patrick burensteinas": "spiritualite",
    "paulo coelho": "spiritualite",
    "peter deunov": "spiritualite",
    "rhonda byrne": "spiritualite",
    "robert lissen": "spiritualite",
    "sonia choquette": "spiritualite",
    "wayne dyer": "spiritualite",
    "joe vitale": "spiritualite",
    "joe dispenza": "spiritualite",
    "kevin trudeau": "spiritualite",
    "louise hay": "spiritualite",
    "joseph murphy": "spiritualite",
    "john kehoe": "spiritualite",
    "jiddu krishnamurti": "spiritualite",
    "maxwell maltz": "developpement",
    "dan millman": "spiritualite",
    "dante alighieri": "litterature",
    "yuval noah harari": "litterature",
}

TITLE_CATEGORY_OVERRIDES = {
    "entrepreneuriat": "finance",
    "chevre de ma mere": "litterature",
    "plus grand vendeur": "leadership",
}

CATEGORY_RULES = (
    ("cybersecurite", ("cyber", "cybercriminalite", "cybersecurite", "cybercrime", "cyberguerre", "piratage", "rancongiciel", "passkeys")),
    ("meditation", ("meditation", "meditations", "meditez", "respirez", "audio guide")),
    ("finance", ("finance", "finances", "financier", "financiere", "argent", "riche", "riches", "richesse", "richesses", "cashflow", "millionnaire", "millionnaires", "entrepreneuriat")),
    ("psychologie", ("emotion", "emotions", "stress", "conflit", "conflits", "amour", "mariage", "blessure", "blessures", "manipuler", "psychologie", "psychologique", "confiance")),
    ("spiritualite", ("spirituel", "spirituelle", "spiritualite", "eveil", "dieu", "karma", "secret", "secrets", "intention", "intentions", "vibration", "vibrations", "lumiere", "subconscient", "foi")),
    ("litterature", ("philosophie", "philosophique", "spinoza", "tao te king", "culture generale", "divine comedie", "xxe siecle", "histoire")),
    ("leadership", ("leadership", "strategie", "strategies", "guerre", "guerres", "pouvoir", "pouvoirs", "persuasion", "convaincre", "charisme", "seduction", "productivite", "objectif", "objectifs", "succes", "reussite", "excellence", "projet", "projets", "vente")),
)

THEME_RULES = (
    ("intelligence-artificielle", ("intelligence artificielle", "cybercriminalite", "cybersecurite", "cybercrime", "cyberguerre", "ia", "numerique", "post-quantique")),
    ("cybersecurite", ("cyber", "cybercriminalite", "cybersecurite", "cybercrime", "cyberguerre", "piratage", "rancongiciel", "passkeys", "identite", "securite")),
    ("strategie", ("strategie", "strategies", "guerre", "guerres", "lois du pouvoir", "ocean bleu")),
    ("influence", ("persuasion", "convaincre", "charisme", "seduction", "influencer", "manipuler", "plus grand vendeur")),
    ("productivite", ("productivite", "gestion du temps", "objectif", "objectifs", "sprint", "projet", "projets", "temps")),
    ("memoire", ("memoire",)),
    ("motivation", ("motivation", "succes", "reussite", "reussir", "limite", "limites", "determination", "rage de reussir", "potentiel")),
    ("stress", ("stress", "stressant")),
    ("emotions", ("emotion", "emotions", "negatives")),
    ("psychologie", ("psychologie", "psychologique", "blessure", "blessures", "auto-sabotage")),
    ("relations", ("amour", "mariage", "relation", "relations", "conflit", "conflits")),
    ("confiance-en-soi", ("confiance", "estime", "subconscient", "auto-hypnose", "croyez en vous")),
    ("spiritualite", ("spirituel", "spirituelle", "spiritualite", "eveil", "dieu", "karma", "secret", "intention", "vibration", "lumiere", "foi", "guerrier de la lumiere")),
    ("philosophie", ("philosophie", "philosophique", "spinoza", "tao te king", "lois de l'esprit", "sens du bonheur")),
    ("argent", ("finance", "finances", "financier", "financiere", "argent", "riche", "riches", "richesse", "cashflow", "millionnaire", "prosperite")),
    ("histoire", ("histoire", "divine comedie", "xxe siecle")),
    ("culture-generale", ("culture generale",)),
    ("meditation", ("meditation", "meditations", "meditez", "respirez")),
)

PUBLIC_PREFIXES = ("categorie-", "theme-", "langue-")
TAG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,31}$")


def _fold(value: str) -> str:
    value = unicodedata.normalize("NFKD", str(value or ""))
    value = "".join(char for char in value if not unicodedata.combining(char))
    return " ".join(value.lower().replace("_", " ").split())


def _contains(needle: str, text: str) -> bool:
    """Whole-word match on folded text (#476): no substring surprises."""
    if not needle or not text:
        return False
    return re.search(r"(?<!\w)" + re.escape(needle) + r"(?!\w)", text) is not None


def _score_rules(rules, title: str, folder: str) -> tuple[dict, dict]:
    """Weighted rule hits: title 3, folder 1 (#476)."""
    scores: dict[str, int] = {}
    reasons: dict[str, list[str]] = {}
    for slug, needles in rules:
        for needle in needles:
            if _contains(needle, title):
                scores[slug] = scores.get(slug, 0) + 3
                reasons.setdefault(slug, []).append(f"titre: {needle}")
            elif _contains(needle, folder):
                scores[slug] = scores.get(slug, 0) + 1
                reasons.setdefault(slug, []).append(f"dossier: {needle}")
    return scores, reasons


def _confidence(score: int) -> str:
    if score >= 6:
        return "high"
    if score >= 3:
        return "medium"
    return "low"


def classify_public_item(display_name: str, folder_name: str = "") -> dict:
    """Return one proposed category, up to three themes and the language.

    The folder is only a prior (weight 2), never a decision: a strong title
    match wins.  Under the confidence threshold the proposal needs a human
    review (#477) instead of falling back to a default category.
    """
    folder = _fold(folder_name)
    title = _fold(display_name)
    category_scores, category_reasons = _score_rules(CATEGORY_RULES, title, folder)
    prior = FOLDER_CATEGORIES.get(folder)
    if prior:
        category_scores[prior] = category_scores.get(prior, 0) + 2
        category_reasons.setdefault(prior, []).append(f"dossier auteur: {folder}")
    for phrase, slug in TITLE_CATEGORY_OVERRIDES.items():
        if _contains(phrase, title):
            category_scores[slug] = category_scores.get(slug, 0) + 6
            category_reasons.setdefault(slug, []).append(f"titre éditorial: {phrase}")

    category = None
    best_score = 0
    for slug, score in category_scores.items():
        if score > best_score:
            category, best_score = slug, score
    confidence = _confidence(best_score) if category else "low"

    theme_scores, theme_reasons = _score_rules(THEME_RULES, title, folder)
    themes = [
        slug for slug, _score in sorted(
            theme_scores.items(), key=lambda pair: (-pair[1], pair[0])
        )[:3]
    ]
    reasons = (category_reasons.get(category, []) if category else [])[:4]
    for theme in themes:
        reasons.extend(theme_reasons.get(theme, [])[:1])
    return {
        "category": category,
        "themes": themes,
        "language": "fr",
        "confidence": confidence,
        "needs_review": confidence == "low",
        "reasons": reasons[:6],
    }


def classification_tags(classification: dict) -> list[str]:
    tags = []
    if classification.get("category") and not classification.get("needs_review"):
        tags.append(f"categorie-{classification['category']}")
    tags.extend(f"theme-{theme}" for theme in classification.get("themes", []))
    tags.append(f"langue-{classification.get('language') or 'fr'}")
    return tags


def merge_public_tags(
    existing: list[str] | tuple[str, ...] | None,
    classification: dict,
    *,
    replace: bool = False,
) -> list[str]:
    """Merge a proposal with private tags, preserving manual public facets.

    ``replace=True`` is for the initial editorial backfill.  The publication
    path uses the default: an existing category/theme/language always wins.
    """
    current: list[str] = []
    for raw in existing or []:
        tag = str(raw).strip().lower()
        if TAG_RE.fullmatch(tag) and tag not in current:
            current.append(tag)
    if replace:
        current = [tag for tag in current if not tag.startswith(PUBLIC_PREFIXES)]
    else:
        if any(tag.startswith("categorie-") for tag in current):
            classification = {**classification, "category": None}
        if any(tag.startswith("theme-") for tag in current):
            classification = {**classification, "themes": []}
        if any(tag.startswith("langue-") for tag in current):
            classification = {**classification, "language": None}

    proposed = classification_tags(classification)
    if classification.get("category") is None:
        proposed = [tag for tag in proposed if not tag.startswith("categorie-")]
    if not classification.get("themes"):
        proposed = [tag for tag in proposed if not tag.startswith("theme-")]
    if classification.get("language") is None:
        proposed = [tag for tag in proposed if not tag.startswith("langue-")]
    for tag in proposed:
        if TAG_RE.fullmatch(tag) and tag not in current:
            current.append(tag)
    return current[:20]
