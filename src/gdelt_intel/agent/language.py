"""Which language a question is in, for the few words that code itself has to say in it."""

from __future__ import annotations

import re

_WORDS = {
    "en": "the and is what which who when where why how did does of in to for about are there any "
    "please news happened latest",
    "es": "el la los las que qué es en de del una un para por cómo dónde cuándo quién hay esta "
    "este mi mis semana noticias pasó dice",
    "de": "der die das und ist was wer wie wo wann warum in im ein eine für von mit nicht gibt uns "
    "unsere bitte geschah heißt passiert nachrichten",
    "fr": "le la les des et est que quoi qui où quand pourquoi dans en une un pour sur est-il "
    "cette ce passé semaine nouvelles avec nous",
    "it": "il lo la gli che cosa è chi dove quando perché in di del una un per questa questo "
    "successo settimana notizie con",
    "pt": "o a os as que é quem onde quando por em no na do da uma um para esta este aconteceu "
    "semana notícias com",
}
_KNOWN = {code: frozenset(words.split()) for code, words in _WORDS.items()}


def language_of(text: str) -> str:
    """A guess for the six languages that have fixed words here. Nothing for any other."""
    words = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", text.lower())
    scores = {code: sum(w in known for w in words) for code, known in _KNOWN.items()}
    best = max(scores, key=lambda code: scores[code])
    if scores[best] and scores[best] > scores["en"]:
        return best
    # "mexico news" has hardly a small word, and needs none
    return "en" if scores["en"] or text.isascii() else ""


#: Before the parts of a question that nothing was found on, and the word before the last of them.
NOTHING_ABOUT = {
    "en": ("I found nothing about", "or"),
    "es": ("No encontré nada sobre", "ni"),
    "de": ("Nichts gefunden habe ich zu:", "oder"),
    "fr": ("Je n'ai rien trouvé sur", "ni"),
    "it": ("Non ho trovato nulla su", "né"),
    "pt": ("Não encontrei nada sobre", "nem"),
}


def nothing_about(parts: list[str], typed: str) -> str:
    """ "I found nothing about anti-corruption or gifts." """
    before, link = NOTHING_ABOUT.get(language_of(typed), NOTHING_ABOUT["en"])
    named = f" {link} ".join(filter(None, [", ".join(parts[:-1]), *parts[-1:]]))
    return f"{before} {named}."
