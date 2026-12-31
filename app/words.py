"""Finding a phrase in the client's message.

A phrase is written the way people type it:
    pay * online    the star can be nothing or up to three words
    booking*        a star at the end of a word allows any ending
    # pages         a number, or a word like "five"
"""
import re
from functools import lru_cache

NUMBER = r"(?:\d{1,3}\s?(?:-|to)\s?)?(?:\d{1,3}|two|three|four|five|six|seven|eight|nine|ten)"
WORD = r"[^\s.,;:!?\n]+"

# "we don't need online payment", "no login", "login nahi chahiye"
BEFORE = re.compile(r"(?:\bno|\bwithout(?: any)?|\b(?:do not|don['’]?t|dont|does not|doesn['’]?t|did not|won['’]?t|will not|not) (?:need|want|require|have to have)(?: (?:any|a|an|the|to))*|\bno need (?:for|of)(?: (?:any|a|an|the))?)\s+(?:(?:any|online|a|an|the|customer|user)\s+)?$", re.I)
AFTER = re.compile(r"^\s*(?:is |are )?(?:not (?:needed|required|necessary)|nahi+n? chahiye|nahi+n? chaiye|mat )", re.I)


@lru_cache(maxsize=None)
def pattern(phrase):
    out = []
    for token in phrase.split():
        if token == "*":
            out.append(None)
        elif token == "#":
            out.append(NUMBER)
        else:
            open_end = token.endswith("*")
            out.append(re.escape(token.strip("*")) + (r"[\w-]*" if open_end else ""))
    rx, gap = "", ""
    for n, token in enumerate(out):
        if token is None:
            # a star at the very end is the next word ("photos of our work" keeps "work"), in the middle it may be empty
            if n == len(out) - 1:
                rx += rf"\s+(?:(?:my|our|the|a|an|your|his|her|their)\s+)?{WORD}"
            else:
                gap = rf"(?:\s+{WORD}){{0,3}}?"
            continue
        rx += (gap + r"\s+" if rx else "") + token
        gap = ""
    return re.compile(rf"(?<![\w]){rx}(?![\w])", re.I)


def refused(text, start, end):
    """True when the client says they do not want this."""
    return bool(BEFORE.search(text[max(0, start - 50):start]) or AFTER.search(text[end:end + 30]))


def find(text, phrases):
    """Every place where one of the phrases appears, first one first: (start, end)."""
    hits = {m.span() for p in phrases for m in pattern(p).finditer(text)}
    return sorted(hits, key=lambda s: (s[0], -s[1]))


def exact(text, words):
    """Check 1. Are these words really in the message? Returns their place, or None."""
    words = (words or "").strip()
    at = text.find(words) if words else -1
    return (at, at + len(words)) if at >= 0 else None


EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w₹$€£.,])\+?\d(?:[\s().-]?\d){8,13}(?!\w)")


def hide_contacts(text):
    """Phone numbers and emails are replaced before the text goes to the AI."""
    return PHONE.sub("[phone]", EMAIL.sub("[email]", text))
