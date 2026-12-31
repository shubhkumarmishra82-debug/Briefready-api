"""The two checks that give every point its label.

Check 1: are the words really in the client's message?
Check 2: could two different websites both fit those words?

The AI never reaches this decision. The same message always gets the same labels.
"""
import json
import re
from datetime import date
from pathlib import Path

from .words import exact, find, refused

CONFIRMED, UNCLEAR, MISSING = "Confirmed", "Unclear", "Missing"
CARDS = json.loads((Path(__file__).parent / "cards.json").read_text(encoding="utf-8"))
CARD = {c["id"]: c for c in CARDS}


def point(id, name, label, why, words=None, text="", **more):
    start, end = words or (None, None)
    if words:  # no loose spaces or commas around a quote
        end = start + len(text[start:end].rstrip(" ,\n"))
    return {"id": id, "name": name, "label": label, "why": why, "start": start, "end": end, "words": text[start:end] if words else "",
            "value": "", "source": "words" if words else "", "choice": None, "question": "", "ask": "text", "asked": False, "answered": False, "note": "", **more}


# ---------- points with a picture ----------
def check_card(card, text, extra=()):
    """`extra` holds places the AI pointed at. They go through the same two checks."""
    hits = sorted(set(find(text, card["words"])) | set(extra), key=lambda s: (s[0], -s[1]))
    a, b = find(text, card["a"]["says"]), find(text, card["b"]["says"])
    no = [h for h in hits + a + b if refused(text, *h)]
    a, b, hits = ([h for h in group if h not in no] for group in (a, b, hits))
    # "calendar" alone says nothing about booking. Such words count only next to the card's own words,
    # while a few, like "payment gateway", are clear by themselves.
    if not hits and not find(text, card["alone"]):
        a, b = [], []
    asked = {"question": card["question"], "ask": "picture"}
    if not hits and not a and not b:
        if no:
            return point(card["id"], card["name"], CONFIRMED, "The client says they do not want this.", no[0], text, choice="none", value="Not needed", **asked)
        return None
    if bool(a) != bool(b):
        side, place = ("a", a[0]) if a else ("b", b[0])
        return point(card["id"], card["name"], CONFIRMED, "Only one kind of website fits these words.", place, text, choice=side, value=card[side]["title"], **asked)
    why = "The message points to both kinds of website." if a and b else "Two different websites both fit these words."
    return point(card["id"], card["name"], UNCLEAR, why, (hits or a)[0], text, **asked)


# ---------- points without a picture ----------
MONTH = r"(?:jan(?:uary)?|feb(?:ruary)?|mar(?:ch)?|apr(?:il)?|may|june?|july?|aug(?:ust)?|sept?(?:ember)?|oct(?:ober)?|nov(?:ember)?|dec(?:ember)?)"
DATE = re.compile(rf"\b(?:(?P<d1>\d{{1,2}})(?:st|nd|rd|th)?(?: of)? (?P<m1>{MONTH})\b|(?P<m2>{MONTH})\.? (?P<d2>\d{{1,2}})(?:st|nd|rd|th)?\b(?! ?(?:k|%))|(?P<d3>\d{{1,2}})[/.-](?P<m3>\d{{1,2}})[/.-](?:\d{{4}}|\d{{2}})\b)(?:,? 20\d\d\b)?", re.I)
SPAN = re.compile(r"\b(?:\d{1,3}|one|two|three|four|five|six|a)(?:\s?(?:-|to)\s?\d{1,3})?\s(?:day|week|month|din|hafte)s?\b", re.I)
DUE = re.compile(r"\b(?:by|before|until|till|deadline|due|within|in|launch\w*|go live|live|ready|complet\w*|finish\w*|deliver\w*|need(?:ed)? it|takes?)\b[^.!?\n]{0,25}$", re.I)
HURRY = ["make it fast", "make it quick*", "as soon as possible", "soon as possible", "asap", "a.s.a.p", "urgent*", "done * quickly", "need * quickly", "very fast", "need it fast", "need * soon", "done soon", "ready soon", "jaldi", "right away", "short deadline", "tight deadline", "need * next week", "need * next month", "need * this week", "need * this month"]
MONEY = re.compile(r"(?:(?:₹|(?<![a-z])rs\.?|(?<![a-z])inr|\$|(?<![a-z])usd|€|£)\s?\d[\d,]*(?:\.\d+)?\s?(?:k\b|lakhs?\b)?(?:\s?(?:-|to)\s?(?:₹|rs\.?|\$|€|£)?\s?\d[\d,]*k?)?|\b\d[\d,]*\s?k?\s?(?:rupees|rs\b|inr|usd|dollars|euros|pounds|\$|€|£|₹))", re.I)
SPEND = re.compile(r"\b(?:budget|spend|pay you|max(?:imum)?|kharch\w*)\b", re.I)
CHEAP = ["cheap*", "affordable price*", "affordable rate*", "affordable cost", "affordable website", "low budget", "small budget", "limited budget", "tight budget", "reasonable price", "reasonable rate*", "sasta", "kam budget", "budget kam", "budget is *", "low cost"]
TEXT_US = [f"{who} {verb} * {what}" for who in ("i", "we") for verb in ("will give", "will provide", "will send", "will write", "will share", "can give", "can provide") for what in ("text", "content")] + [
    "we have * content ready", "i have * content ready", "content is ready", "content ready", "content is written", "text is ready", "i have * content written", "we have * content written",
    "content will be provided", "content is provided", "all content provided", "content main dunga", "content hum denge"]
TEXT_YOU = ["write * content for", "you * write * content", "you * write * text", "need * content writing", "content writing", "copywriting", "write the copy", "content bhi likh*"]
TEXT_WORD = ["website content", "all the content", "all content", "my content", "our content", "content for *", "content and *", "copy and images", "text and photos", "text and images"]
DONE = re.compile(r"\b(?:it(?:'s| is| will be)|(?:the )?(?:work|job|project|website|site) (?:is|will be)|accept\w*(?: it)?|consider(?:ed)? it) (?:done|finished|complete[d]?|accepted)?\s?(?:when|once|only if)\b[^.!?\n]{4,120}", re.I)
STYLE = re.compile(r"\b(?:modern|professional|clean(?! the| up)|beautiful|attractive|stylish|elegant|sleek|premium|eye[ -]catching|(?:good|nice)[ -]looking|unique|awesome)(?:(?:,| and| &)? [\w-]+){0,4}? (?:website|site|web ?page|page|design|look|layout|ui|theme|style)\b|\blook(?:s|ing)?(?: [\w-]+){0,2}? (?:modern|professional|clean|beautiful|attractive|stylish|elegant|sleek|premium|good|nice)\b|\baccha dikh\w*", re.I)
LIKE = ["similar to *", "something like *", "looks like *", "look like *", "just like *", "same as *", "jaisa", "jaisi"]
LINK = re.compile(r"\b(?:https?://|www\.)[^\s,)]+", re.I)
STOP = r"(?:where|that|which|who|with|and|so|but|to|on|in|at|from|because|i|we|it|please|having|using|ke|is|are)"
KIND = [re.compile(rf"\b(?:website|web site|site|web ?page|webpage|online store|online shop|portal|blog)\s+(?:for|about)\s+(?:(?:my|our|the|a|an|his|her|their)\s+)?(?!{STOP}\b|speed|seo|search|better|mobile|performance|more)[\w&'’-]+(?:\s+(?!{STOP}\b)[\w&'’-]+){{0,3}}", re.I),
        re.compile(rf"\b(?:my|our|meri|mere|hamari|hamare|humare|apni|apne)\s+(?!{STOP}\b|website|site|new|old|own|current|existing)[\w&'’-]+(?:\s+(?!{STOP}\b)[\w&'’-]+){{0,2}}\s+(?:ke liye\s+(?:ek\s+)?)?(?:website|site)\b", re.I),
        re.compile(r"\b(?!(?:a|an|the|my|our|new|simple|basic|modern|good|nice|professional|clean|responsive|this|that|your|own|one|full|complete|small|page|wordpress|wix|existing|current|entire|whole|of|for|on|in|to|and|or|build|design|create|make|need|want|company|business|personal|static|dynamic|beautiful|big|old|fast|quality|great|functional|fully-functional|user-friendly|high-quality|stunning|amazing|mobile-friendly|informative|single|shopify|webflow|custom|live|another|first|actual|multilingual|attractive|premium|stylish|elegant|sleek|bilingual|minimal|normal|cheap|good-looking|unique|ka|ki|ek|mera|meri|hai|chahiye|you|is|with|existing|sample|demo|similar|other|every|any|some|reference|test|staging|main|official|working|perfect|awesome|cool|very)\b)[a-z][\w'’-]+ (?:website|web site)\b", re.I)]
MONTHS = "jan feb mar apr may jun jul aug sep oct nov dec".split()


def real_date(m):
    day = int(m["d1"] or m["d2"] or m["d3"])
    month = int(m["m3"]) if m["m3"] else MONTHS.index((m["m1"] or m["m2"])[:3].lower()) + 1
    if m["m3"] and month > 12:  # written as month/day
        day, month = month, day
    try:
        return bool(date(2028, month, day))
    except ValueError:
        return False


def check_kind(text):
    for rx in KIND:
        if m := rx.search(text):
            return point("kind", "What it is for", CONFIRMED, "The client says what the website is for.", m.span(), text, question="What is the website for?")
    return point("kind", "What it is for", MISSING, "The message does not say.", question="What is the website for?")


def check_size(text):
    p = check_card(CARD["size"], text)
    return p or point("size", "Website size", MISSING, "The message does not say how many pages.", question=CARD["size"]["question"], ask="picture")


def check_look(text):
    link, style = LINK.search(text), find(text, LIKE) or [m.span() for m in STYLE.finditer(text)]
    if not link and not style:
        return None
    q = "What do you like about that website?" if link or find(text, LIKE) else "Which website do you like the look of? You can paste a link."
    return point("look", "Look and style", UNCLEAR, "People can picture very different designs from these words.", link.span() if link else style[0], text, question=q)


def check_date(text):
    q = {"question": "What date do you need it by?", "ask": "date"}
    dates = [m for m in DATE.finditer(text) if real_date(m)]
    spans = [m for m in SPAN.finditer(text) if re.search(r"\b(?:in|within|takes?|deadline|deliver\w*)\b[^.!?\n]{0,12}$", text[:m.start()], re.I)]
    for m in dates + spans:
        if DUE.search(text[max(0, m.start() - 45):m.start()]) or re.match(r"\s*(?:tak|se pehle|deadline)\b", text[m.end():], re.I):
            return point("date", "Deadline", CONFIRMED, "There is a real date or number of days.", m.span(), text, **q)
    if dates:
        return point("date", "Deadline", UNCLEAR, "There is a date, but it may not be the deadline.", dates[0].span(), text, **q)
    if hurry := find(text, HURRY):
        return point("date", "Deadline", UNCLEAR, "There is no date in these words.", hurry[0], text, **q)
    return point("date", "Deadline", MISSING, "The message does not give a date.", **q)


def check_budget(text):
    q = {"question": "What budget do you have in mind?", "ask": "budget"}
    money = list(MONEY.finditer(text))
    for m in money:
        if SPEND.search(text[max(0, m.start() - 40):m.start()]) or re.match(r"\s*(?:budget|max|is my budget|total)", text[m.end():], re.I):
            return point("budget", "Budget", CONFIRMED, "There is a real amount.", m.span(), text, **q)
    if money:
        return point("budget", "Budget", UNCLEAR, "There is an amount, but it may not be the budget.", money[0].span(), text, **q)
    if cheap := find(text, CHEAP):
        return point("budget", "Budget", UNCLEAR, "There is no amount in these words.", cheap[0], text, **q)
    return point("budget", "Budget", MISSING, "The message does not give an amount.", **q)


def check_text(text):
    q = {"question": "Who will write the text for the website?", "ask": "writer"}
    us, you = ([h for h in find(text, phrases) if not refused(text, *h)] for phrases in (TEXT_US, TEXT_YOU))
    if bool(us) != bool(you):
        return point("text", "Text and photos", CONFIRMED, "The client says who writes it.", (us or you)[0], text, value="The client gives it" if us else "The developer writes it", **q)
    if word := us or find(text, TEXT_WORD):
        return point("text", "Text and photos", UNCLEAR, "The words do not say who writes it.", word[0], text, **q)
    return point("text", "Text and photos", MISSING, "The message does not say who writes it.", **q)


def check_done(text):
    q = {"question": "What must work before you call it finished?"}
    if m := DONE.search(text):
        return point("done", "Finish line", CONFIRMED, "The client says when the work is finished.", m.span(), text, **q)
    return point("done", "Finish line", MISSING, "The message does not say when the work counts as finished.", **q)


def read(text, ai_places=None):
    """Read a whole message. `ai_places` is {card id: [(start, end)]} from the AI step, already checked against the text."""
    ai_places = ai_places or {}
    points = [check_kind(text)]
    points += [p for c in CARDS if c["id"] != "size" and (p := check_card(c, text, ai_places.get(c["id"], ())))]
    points += [p for p in (check_size(text), check_look(text), check_date(text), check_budget(text), check_text(text), check_done(text)) if p]
    for p in points:  # check 1 again, on the finished result: no label may rest on words that are not there
        if p["words"] and not exact(text, p["words"]):
            raise AssertionError("A quote is not in the message")
    return points
