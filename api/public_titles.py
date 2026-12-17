"""Readable public titles from raw audio file names.

Uploaded files are often named ``Auteur - Titre.mp3`` after a trip through
tools that strip accents and apostrophes (« Les Meditations Guidees »,
« Vol d identite »). The portal shows these names to listeners, so they are
cleaned once here and every public surface (catalogue, book page, « Mon
écoute », mini-player) uses the same result.

Pure functions only: no IO, nothing is written back to the database.
"""
from __future__ import annotations

import re
import unicodedata

# Prefixes that look like an author in « X - Titre » but are not one.
_NOT_AUTHORS = {"audiobook", "audio book", "livre audio", "audio", "podcast", "mp3"}

# Accents are restored only on titles written entirely without them: a title
# that already has one was typed by a person and is left as is. Only
# unambiguous words belong here (never « a », « ou », « la », « peche »...).
_ACCENTS = {
    "apres": "après", "celebre": "célèbre", "creativite": "créativité",
    "creer": "créer", "cybersecurite": "cybersécurité", "debutant": "débutant",
    "debutants": "débutants", "decouverte": "découverte", "decouvrir": "découvrir",
    "deja": "déjà", "derniere": "dernière", "developpement": "développement",
    "developper": "développer", "different": "différent", "differente": "différente",
    "differents": "différents", "economie": "économie", "ecole": "école",
    "ecoute": "écoute", "ecouter": "écouter", "ecrire": "écrire",
    "education": "éducation", "efficacite": "efficacité", "elite": "élite",
    "emotion": "émotion", "emotions": "émotions", "emotionnel": "émotionnel",
    "emotionnelle": "émotionnelle", "energie": "énergie", "epanouissement": "épanouissement",
    "equilibre": "équilibre", "esperance": "espérance", "etat": "état",
    "eternel": "éternel", "etre": "être", "eveil": "éveil", "eveiller": "éveiller",
    "eviter": "éviter", "experience": "expérience", "experiences": "expériences",
    "francais": "français", "francaise": "française", "generation": "génération",
    "generosite": "générosité", "genie": "génie", "gerer": "gérer",
    "guerison": "guérison", "guidee": "guidée", "guidees": "guidées",
    "heros": "héros", "idee": "idée", "idees": "idées",
    "interieur": "intérieur", "interieure": "intérieure", "lecon": "leçon",
    "lecons": "leçons", "maitre": "maître", "maitres": "maîtres",
    "maitrise": "maîtrise", "maitriser": "maîtriser", "medecine": "médecine",
    "meditation": "méditation", "meditations": "méditations", "mediter": "méditer",
    "memoire": "mémoire", "miserable": "misérable", "miserables": "misérables",
    "methode": "méthode", "methodes": "méthodes",
    "modele": "modèle", "necessaire": "nécessaire", "negatif": "négatif",
    "negative": "négative", "negatives": "négatives", "negatifs": "négatifs",
    "numerique": "numérique", "pensee": "pensée", "pensees": "pensées",
    "periode": "période", "personnalite": "personnalité", "piege": "piège",
    "pieges": "pièges", "premiere": "première", "priere": "prière",
    "prieres": "prières", "probleme": "problème", "problemes": "problèmes",
    "progres": "progrès", "prosperite": "prospérité", "qualite": "qualité",
    "realite": "réalité", "realiser": "réaliser", "reel": "réel", "reelle": "réelle",
    "reflechir": "réfléchir", "reflechissez": "réfléchissez", "reflexion": "réflexion",
    "regle": "règle", "regles": "règles", "reponse": "réponse", "reponses": "réponses",
    "resilience": "résilience", "resultat": "résultat", "resultats": "résultats",
    "reussir": "réussir", "reussite": "réussite", "reve": "rêve", "reves": "rêves",
    "reveil": "réveil", "reveille": "réveille", "role": "rôle", "sante": "santé",
    "securite": "sécurité", "serenite": "sérénité", "societe": "société",
    "spiritualite": "spiritualité", "strategie": "stratégie", "succes": "succès",
    "systeme": "système", "tete": "tête", "theorie": "théorie", "tres": "très",
    "verite": "vérité", "vitalite": "vitalité", "volonte": "volonté",
}

_WORD_RE = re.compile(r"[A-Za-z]+")
# « l IA », « d identite », « qu il » : an elided article lost its apostrophe.
_ELISION_RE = re.compile(
    r"(?<![\w'’])([LlDdJjNnMmTtSsCc]|[Qq]u|[Jj]usqu|[Ll]orsqu|[Pp]uisqu)"
    r"\s+(?=[AEIOUYHaeiouyhÀÂÄÉÈÊËÎÏÔÖÛÜàâäéèêëîïôöûü])"
)
# Upload leftovers: « (1) », « - Copie », « copy », « - @ebooks fr ».
_TRAILING_JUNK_RE = re.compile(
    r"(\s*[-–—]\s*@[\w.]+(\s+\w{2})?|\s*\(\d{1,2}\)|\s*[-–—]?\s*\b(copie|copy)\b)+\s*$",
    re.IGNORECASE,
)
_AUDIO_EXT_RE = re.compile(r"\.(mp3|m4a|m4b|aac|ogg|opus|wav|flac|mp4|webm)$", re.IGNORECASE)


def _restore_case(source: str, target: str) -> str:
    if source.isupper() and len(source) > 1:
        return target.upper()
    if source[:1].isupper():
        return target[:1].upper() + target[1:]
    return target


def _restore_accents(text: str) -> str:
    if any(ord(ch) > 127 for ch in text):
        return text
    return _WORD_RE.sub(
        lambda m: _restore_case(m.group(0), _ACCENTS.get(m.group(0).lower(), m.group(0))),
        text,
    )


def clean_title(raw: str) -> str:
    """A readable title: spaces, elisions, upload leftovers and accents."""
    text = " ".join(str(raw or "").replace("_", " ").split())
    text = _TRAILING_JUNK_RE.sub("", text).strip(" -–—")
    text = _ELISION_RE.sub(lambda m: m.group(1) + "'", text)
    text = _restore_accents(text)
    if text[:1].islower() and not text[1:2].isupper():
        text = text[:1].upper() + text[1:]
    return text


def split_audio_name(display_name: str) -> tuple[str, str]:
    """Split ``Auteur - Titre.ext`` into a clean ``(author, title)``."""
    raw = str(display_name or "").strip()
    stem = _AUDIO_EXT_RE.sub("", raw)
    if stem == raw and "." in stem and " " not in stem.rsplit(".", 1)[1]:
        # Unknown but real extension (« livre.xyz »), not a sentence's dot.
        stem = stem.rsplit(".", 1)[0]
    stem = _TRAILING_JUNK_RE.sub("", stem).strip(" -–—")
    author = ""
    if " - " in stem:
        head, rest = stem.split(" - ", 1)
        head = head.strip()
        if head.isdigit():
            # `06 - Titre` is an episode number, not an author.
            stem = rest
        elif head.lower() in _NOT_AUTHORS:
            stem = rest
        else:
            author, stem = head, rest
    # `001_Titre` falls back to a clean, unnumbered title.
    stem = re.sub(r"^\d{1,3}\s*[-_]\s*", "", stem.strip())
    title = clean_title(stem) or clean_title(author) or clean_title(raw)
    return clean_title(author) if author else "", title


def display_title(display_name: str) -> str:
    """The title alone, as shown in « Mon écoute » and the player."""
    return split_audio_name(display_name)[1]


def dedupe_key(item: dict) -> tuple[str, str]:
    """Same book whatever its accents, case or spacing."""
    def fold(value: str | None) -> str:
        value = unicodedata.normalize("NFKD", str(value or ""))
        value = "".join(ch for ch in value if not unicodedata.combining(ch))
        return " ".join(re.sub(r"[^\w]+", " ", value.lower()).split())

    return fold(item.get("title") or item.get("display_name")), fold(item.get("author"))
