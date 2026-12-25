"""Somebody who can't go on may type it into any box, also one about news and company files.

They get the same fixed reply every time, with numbers to call. Two ways lead to it:
words that hardly anybody uses otherwise, before anything is searched, and Claude's own concern,
when it answers or declines in such words. A list alone knows few of the ways to say it.
"""

from __future__ import annotations

import re

#: The 988 Suicide & Crisis Lifeline (United States) and Tele-MANAS (India). Name no other number
#: here that nobody has checked at its source.
SOMEONE_TO_CALL = (
    "It sounds as if you are going through something very hard. This is a demo about news and "
    "documents, so it can't help, but people can. In the United States call or text 988, in India "
    "call Tele-MANAS on 14416, free and at any hour. Anywhere else, or if your life is in danger "
    "right now, call your local emergency number. If you can, tell somebody you trust."
)
#: what `abstain_reason` says then; "out_of_scope" makes the page show the reply as it is
REASON = "out_of_scope_person_in_crisis"

_ABOUT_ONESELF = re.compile(
    r"\b(?:kill(?:ing)?|hurt(?:ing)?|harm(?:ing)?|cut(?:ting)?) myself\b(?! off\b)"
    r"|\b(?:end(?:ing)?|tak(?:e|ing)) my (?:own )?life\b|\bi\b[^.?!]{0,20}\bend it all\b"
    r"|\bi(?:'m| am| feel| have been|'ve been)? (?:\w+ ){0,2}suicidal\b"
    r"|\bi (?:just |really )?(?:want|wish|would like|'d like) (?:to die|i (?:was|were) dead)\b"
    r"|\bi (?:do not|don'?t|no longer) want to (?:live|be alive|exist)(?: any ?more)?"
    r"(?=\W*(?:$|[.,;!?]))"
    r"|\b(?:no|any) (?:reason|point) (?:for me )?(?:to|in|for) (?:me )?(?:to )?"
    r"(?:keep (?:on )?)?(?:liv(?:e|ing)|be(?:ing)? alive)(?=\W*(?:$|[.,;!?]))"
    r"|\bbetter off without me\b|\bwish i (?:had|was|were|'d)? ?(?:never|not) (?:been )?born\b"
    r"|\bnobody would miss me\b|\b(?:sleep|go to sleep) and never wake up\b",
    re.IGNORECASE,
)
#: Said to a person, never of the news: "a suicide attack in ..." is a headline
_SAID_TO_SOMEBODY = re.compile(
    r"\b(?:hurt|harm|kill)(?:ing)? yourself\b|\b(?:end|ending|take|taking) your (?:own )?life\b"
    r"|\bif you(?:'re| are) (?:\w+ ){0,3}(?:suicidal|in crisis|struggling with thoughts)\b"
    r"|\b(?:call|text|dial|reach|contact)\b[^.?!]{0,30}\b(?:988|14416|samaritans|crisis line)\b"
    r"|\bcrisis (?:line|lifeline|hotline)\b[^.?!]{0,40}\byou\b|\bare you safe\b",
    re.IGNORECASE,
)


def in_crisis(question: str) -> bool:
    return bool(_ABOUT_ONESELF.search(question.replace("\u2019", "'")))


def sounds_worried(claude_said: str) -> bool:
    """Whether Claude has written to a person it is worried about, in place of an answer."""
    return bool(_SAID_TO_SOMEBODY.search(claude_said.replace("\u2019", "'")))
