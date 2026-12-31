"""What can happen to a brief after the first reading. No web or database code here, so it is easy to test."""
import hashlib
import json
import re
from datetime import date

from .board import ASK_AT_ONCE, ask_order, holds_up, tasks
from .checks import CARD, CONFIRMED, MISSING, UNCLEAR, point, read

WRITER = {"client": "The client gives it", "developer": "The developer writes it"}


class Refused(Exception):
    """Something the person can fix. The text is shown to them."""


def new(message, title=""):
    points = read(message)
    kind = next((p["words"] for p in points if p["id"] == "kind"), "")
    return {"message": message, "title": title or (kind[:1].upper() + kind[1:])[:80] or "Website brief", "points": points, "agreed": {}, "ai": "off", "own": 0}


def get(doc, id):
    p = next((p for p in doc["points"] if p["id"] == id), None)
    if not p:
        raise Refused("This point is no longer in the brief.")
    return p


def fingerprint(doc):
    """Changes whenever the content of the brief changes. An agreement is for one exact fingerprint."""
    lines = [[p["id"], p["name"], p["words"], p["value"], p["note"]] for p in doc["points"]]
    return hashlib.sha256(json.dumps([doc["title"], lines], ensure_ascii=False).encode()).hexdigest()[:16]


# ---------- the client ----------
def waiting(doc):
    """Questions in the client's link that still need an answer."""
    order = {i: n for n, i in enumerate(ask_order(doc["points"]))}
    return sorted((p for p in doc["points"] if p["asked"] and not p["answered"]), key=lambda p: order.get(p["id"], 99))


def answer(doc, id, choice="", text="", today=None):
    p, text = get(doc, id), re.sub(r"\s+", " ", text).strip()
    if not p["asked"] or p["answered"]:
        raise Refused("This question is already answered or closed.")
    done = {"label": CONFIRMED, "answered": True, "source": "answer", "why": "The client answered this."}
    if choice == "undecided":
        p.update(answered=True, why="The client has not decided yet.")
        return
    if p["ask"] == "picture" and choice in ("a", "b"):
        p.update(done, source="picture", choice=choice, value=CARD[p["id"]][choice]["title"], why="The client tapped this picture.")
        return
    if p["ask"] == "picture" and choice == "none" and p["id"] != "size":
        p.update(done, source="picture", choice="none", value="Not needed", why="The client does not need this.")
        return
    if p["ask"] == "writer" and choice in WRITER:
        p.update(done, value=WRITER[choice])
        return
    if p["ask"] == "date" and choice == "nodate":
        p.update(done, value="No fixed date")
        return
    if not text:
        raise Refused("Please write a short answer first.")
    if p["ask"] == "date":
        try:
            day = date.fromisoformat(text)
        except ValueError:
            raise Refused("Please choose a date.") from None
        if day < (today or date.today()):
            raise Refused("That date has already passed. Please choose a later one.")
        p.update(done, value=f"{day.day} {day:%B %Y}")
        return
    if p["ask"] == "picture" or (p["ask"] == "budget" and not re.search(r"\d", text)):
        # Free text can again mean two things, so a person reads it before it counts
        p.update(answered=True, source="answer", value=text, label=UNCLEAR, why="The client explained this in their own words. Read it, then accept it or ask again.")
        return
    p.update(done, value=text)


# ---------- the freelancer ----------
def send(doc, ids=None):
    """Put questions in the client's link, five open ones at most."""
    open_ids = [i for i in ask_order(doc["points"]) if not get(doc, i)["answered"]]
    already = [i for i in open_ids if get(doc, i)["asked"]]
    chosen = already + [i for i in (ids if ids is not None else open_ids) if i in open_ids and i not in already]
    if ids is not None and len(chosen) > ASK_AT_ONCE:
        raise Refused(f"Send {ASK_AT_ONCE} questions at most. Short lists get answered.")
    for i in chosen[:ASK_AT_ONCE]:
        get(doc, i)["asked"] = True


def ask_again(doc, id, question=""):
    p = get(doc, id)
    if not (question or p["question"]):
        raise Refused("Write a question first.")
    if sum(1 for x in waiting(doc) if x["id"] != id) >= ASK_AT_ONCE:
        raise Refused(f"The client already has {ASK_AT_ONCE} open questions.")
    p.update(question=question or p["question"], label=UNCLEAR if p["words"] or p["value"] else MISSING, value="", choice=None,
             source="words" if p["words"] else "", asked=True, answered=False, why="You asked the client about this again.")


def accept(doc, id):
    p = get(doc, id)
    if p["source"] != "answer" or not p["value"]:
        raise Refused("Only an answer from the client can be accepted.")
    p.update(label=CONFIRMED, why="The client explained this and you accepted it.")


def edit(doc, id, name=None, question=None, note=None):
    """The freelancer can rename, reword and add a note. A note never confirms a point: only the client can do that."""
    p = get(doc, id)
    if name is not None:
        p["name"] = name.strip() or p["name"]
    if question is not None:
        p["question"] = question.strip() or p["question"]
    if note is not None:
        p["note"] = note.strip()


def add(doc, name, question):
    if len(doc["points"]) >= 40:
        raise Refused("This brief already has 40 points.")
    doc["own"] += 1
    doc["points"].append(point(f"own{doc['own']}", name.strip(), MISSING, "You added this point.", question=question.strip()))


def remove(doc, id):
    doc["points"].remove(get(doc, id))


# ---------- agreeing ----------
def agree(doc, who, seen):
    """`seen` is the fingerprint of the page the person was looking at. Returns True when both now agree."""
    if seen != fingerprint(doc):
        raise Refused("The brief changed while you were reading. Please check it again.")
    if both_agree(doc):  # a second press must not save the same version twice
        return False
    doc["agreed"][who] = seen
    if not both_agree(doc):
        return False
    for p in doc["points"]:  # now the client has accepted the freelancer's notes too
        if p["note"] and p["label"] != CONFIRMED:
            p.update(label=CONFIRMED, source="note", why="A note from the freelancer that the client agreed to.")
    return True


def both_agree(doc):
    f = fingerprint(doc)
    return doc["agreed"].get("client") == f == doc["agreed"].get("freelancer")


def lines(doc):
    """The brief as both people read it. Every line says where it came from."""
    came = {"words": "The client’s words", "picture": "Picture the client tapped", "answer": "The client’s answer", "note": "Freelancer’s note, agreed"}
    out = []
    for p in doc["points"]:
        text = p["value"] or p["words"] if p["label"] == CONFIRMED else ""
        if p["source"] == "note":
            text = p["note"]
        out.append({"id": p["id"], "name": p["name"], "text": text or "To be confirmed", "open": p["label"] != CONFIRMED, "from": came.get(p["source"], "") if text else f"The client wrote “{p['value']}”. The freelancer still has to read it." if p["value"] else "",
                    "words": p["words"], "note": "" if p["source"] == "note" else p["note"], "card": p["id"] if p["id"] in CARD else None, "choice": p["choice"]})
    return out


def as_text(doc):
    rows = [doc["title"], ""]
    for x in lines(doc):
        rows.append(f"{x['name']}: {x['text']}" + (f" ({x['from']})" if x["from"] else ""))
        if x["note"]:
            rows.append(f"  Note from the freelancer: {x['note']}")
    rows += ["", "What can start"] + [f"{t['name']}: {t['state']}" for t in tasks(doc["points"])]
    return "\n".join(rows + ["", "The client’s message", doc["message"]])


def owner_view(doc):
    count = holds_up(doc["points"])
    return {"title": doc["title"], "message": doc["message"], "points": [p | {"holds": count[p["id"]]} for p in doc["points"]], "tasks": tasks(doc["points"]),
            "order": ask_order(doc["points"]), "ai": doc["ai"], "text": as_text(doc), "lines": lines(doc), **agreement(doc)}


def client_view(doc):
    keep = ("id", "name", "words", "question", "ask")
    asked = [p for p in doc["points"] if p["asked"]]
    return {"title": doc["title"], "questions": [{k: p[k] for k in keep} for p in waiting(doc)], "answered": sum(p["answered"] for p in asked), "asked": len(asked), "lines": lines(doc), **agreement(doc)}


def agreement(doc):
    f = fingerprint(doc)
    return {"seen": f, "agreed": {who: doc["agreed"].get(who) == f for who in ("client", "freelancer")}, "kind": next((p["words"] for p in doc["points"] if p["id"] == "kind"), "")}


def add_ai_points(doc, places):
    """Join points the AI found to a brief that people may already have changed. Existing points stay as they are."""
    have = {p["id"] for p in doc["points"]}
    fresh = [p for p in read(doc["message"], places) if p["id"] not in have and p["id"] in places]
    at = next((n for n, p in enumerate(doc["points"]) if p["id"] == "size"), len(doc["points"]))
    doc["points"][at:at] = fresh
    return len(fresh)


