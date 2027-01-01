"""Decide whether an element is the one a broken selector used to find.

Names are compared word by word rather than as raw text, so ``#firstName``
matches ``first_name`` but ``#pay`` does not match ``payLater``. Healing to
the wrong element is worse than not healing, so unclear cases score 0.
"""

import re
from difflib import SequenceMatcher

# Words that describe the kind of control, not what it is for.
NOISE = {
    "input", "field", "box", "btn", "button", "txt", "text",
    "select", "dropdown", "link", "form", "ctrl", "v",
    "new", "old", "changed", "updated",
}

MIN_SCORE = 0.6
MIN_FUZZY_RATIO = 0.88


def split_words(value: str) -> list[str]:
    """``shippingCity_v2`` -> ``["shipping", "city", "v", "2"]``."""
    return [
        word.lower()
        for word in re.findall(
            r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", value
        )
    ]


def selector_hint(selector: str) -> str:
    """Return the name inside the last part of a CSS selector."""
    attributes = re.findall(r"\[[\w-]+[~|^$*]?=[\"']?([^\"'\]]+)", selector)
    if attributes:
        return attributes[-1]

    names = re.findall(r"[#.]([\w-]+)", selector)
    return names[-1] if names else ""


def _numbers(words: list[str]) -> list[str]:
    return [word for word in words if word.isdigit()]


def name_score(hint: str, value: str) -> float:
    """Score from 0 (different) to 1 (same name) for two names."""
    hint_words, value_words = split_words(hint), split_words(value)
    if not hint_words or not value_words:
        return 0.0

    # address1 and address2 are different fields.
    if _numbers(hint_words) and _numbers(hint_words) != _numbers(value_words):
        return 0.0

    wanted = [w for w in hint_words if w not in NOISE] or hint_words
    found = [
        w for w in value_words
        if w not in NOISE and (not w.isdigit() or w in hint_words)
    ] or value_words

    if wanted == found or "".join(wanted) == "".join(found):
        return 1.0

    if len(wanted) > 1 and sorted(wanted) == sorted(found):
        return 0.8

    # "login-password" is a password; "pay-later" is not "pay".
    if len(found) > len(wanted) and found[-len(wanted):] == wanted:
        return 0.7

    ratio = SequenceMatcher(None, "".join(wanted), "".join(found)).ratio()
    return 0.65 if ratio >= MIN_FUZZY_RATIO else 0.0
