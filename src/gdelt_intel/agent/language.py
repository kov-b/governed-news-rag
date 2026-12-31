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


def surely_foreign(text: str) -> bool:
    """Not English, by two small words, or by one where no English word is. Otherwise one is no
    sign: "was anybody hurt in these events" has as many German words as English ones."""
    words = re.findall(r"[^\W\d_]+(?:-[^\W\d_]+)*", text.lower())
    scores = {code: sum(w in known for w in words) for code, known in _KNOWN.items()}
    most = max(scores.values())
    return most >= scores["en"] + 2 or bool(most and not scores["en"])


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


#: After an answer from the few company files that a search brings: one file, several, and where
#: somebody asked for the highest or the strictest of them.
ONLY_THE_CLOSEST = {
    "en": (
        "This is the one file that fits best, not a full list.",
        "These are the {n} files that fit best, not a full list.",
        "I compared only the {n} files that fit best, not all of them.",
    ),
    "es": (
        "Este es el archivo que mejor encaja, no una lista completa.",
        "Estos son los {n} archivos que mejor encajan, no una lista completa.",
        "Solo comparé los {n} archivos que mejor encajan, no todos.",
    ),
    "de": (
        "Das ist die eine Datei, die am besten passt, keine vollständige Liste.",
        "Das sind die {n} Dateien, die am besten passen, keine vollständige Liste.",
        "Verglichen habe ich nur die {n} Dateien, die am besten passen, nicht alle.",
    ),
    "fr": (
        "C'est le fichier qui correspond le mieux, pas une liste complète.",
        "Ce sont les {n} fichiers qui correspondent le mieux, pas une liste complète.",
        "Je n'ai comparé que les {n} fichiers qui correspondent le mieux, pas tous.",
    ),
    "it": (
        "Questo è il file più adatto, non un elenco completo.",
        "Questi sono i {n} file più adatti, non un elenco completo.",
        "Ho confrontato solo i {n} file più adatti, non tutti.",
    ),
    "pt": (
        "Este é o arquivo que melhor corresponde, não uma lista completa.",
        "Estes são os {n} arquivos que melhor correspondem, não uma lista completa.",
        "Comparei apenas os {n} arquivos que melhor correspondem, não todos.",
    ),
}


#: In place of a "no" about every file, from an answer that rests on a few: one file, several.
NOT_IN_THESE = {
    "en": (
        "Not in the one file that fits best. I haven't read them all.",
        "Not in the {n} files that fit best. I haven't read them all.",
    ),
    "es": (
        "No en el archivo que mejor encaja. No los he leído todos.",
        "No en los {n} archivos que mejor encajan. No los he leído todos.",
    ),
    "de": (
        "Nicht in der einen Datei, die am besten passt. Alle habe ich nicht gelesen.",
        "Nicht in den {n} Dateien, die am besten passen. Alle habe ich nicht gelesen.",
    ),
    "fr": (
        "Pas dans le fichier qui correspond le mieux. Je ne les ai pas tous lus.",
        "Pas dans les {n} fichiers qui correspondent le mieux. Je ne les ai pas tous lus.",
    ),
    "it": (
        "Non nel file più adatto. Non li ho letti tutti.",
        "Non nei {n} file più adatti. Non li ho letti tutti.",
    ),
    "pt": (
        "Não no arquivo que melhor corresponde. Não li todos.",
        "Não nos {n} arquivos que melhor correspondem. Não li todos.",
    ),
}


def not_in_these(files: int, typed: str) -> str:
    code = language_of(typed) if typed else "en"
    one, several = NOT_IN_THESE.get(code, NOT_IN_THESE["en"])
    return (one if files == 1 else several).format(n=files)


#: More records in one question than are looked up.
ONLY_THE_FIRST = {
    "en": "I look up {n} records at a time. I left out {names}.",
    "es": "Busco {n} registros a la vez. He dejado fuera {names}.",
    "de": "Ich schlage {n} Einträge auf einmal nach. Ausgelassen habe ich {names}.",
    "fr": "Je consulte {n} dossiers à la fois. J'ai laissé de côté {names}.",
    "it": "Cerco {n} documenti alla volta. Ho lasciato fuori {names}.",
    "pt": "Consulto {n} registros por vez. Deixei de fora {names}.",
}


def only_the_first(looked_up: int, left_out: list[str], typed: str) -> str:
    """Said by code, because Claude can't know what the search didn't bring. Nothing of whether
    those records exist."""
    code = language_of(typed) if typed else "en"
    words = ONLY_THE_FIRST.get(code, ONLY_THE_FIRST["en"])
    return words.format(n=looked_up, names=", ".join(left_out))


def only_the_closest(files: int, compared: bool, typed: str) -> str:
    """What code says of a list or a comparison that rests on a search. Never how many there are:
    a search can't know that."""
    code = language_of(typed) if typed else "en"
    one, several, best = ONLY_THE_CLOSEST.get(code, ONLY_THE_CLOSEST["en"])
    return (one if files == 1 else best if compared else several).format(n=files)
