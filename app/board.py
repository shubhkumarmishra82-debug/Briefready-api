"""The task board: what can start now, and which question to ask first."""
from .checks import CARD, CARDS, CONFIRMED

ASK_AT_ONCE = 5
ORDER = [c["id"] for c in CARDS if c["id"] != "size"] + ["size", "text", "date", "look", "done", "kind", "budget"]
LOGIN_SIDE = {"files": "b", "account": "b"}


def wanted(p):
    return p["choice"] != "none"


def tasks(points):
    by = {p["id"]: p for p in points}
    cards = [i for i in by if i in CARD and i != "size" and wanted(by[i])]
    rows = [("setup", "Set up the project", [], "")]

    def detail(i):
        p = by[i]
        return CARD[i][p["choice"]]["title"] if p["choice"] in ("a", "b") else p["value"]

    # A login is shared work: files behind a login, accounts and payments all touch it
    gate = [i for i in ("files", "account") if i in cards]
    for i in cards:
        if i != "account":
            rows.append((i, CARD[i]["task"], [i], detail(i)))
        if gate and i == gate[-1]:
            settled = all(by[g]["label"] == CONFIRMED for g in gate)
            skip = settled and not any(by[g]["choice"] in ("b", None) or g == "account" for g in gate)
            rows.append(("login", "Login", gate + [i for i in ("pay",) if i in cards], "Not needed" if skip else ""))
    if "look" in by:
        rows.append(("design", "Visual design", ["look"], by["look"]["value"]))
    rows += [("pages", "Page structure", ["size"], detail("size") if "size" in by else ""), ("text", "Write the text", ["text"], ""),
             ("testing", "Testing plan", cards + ["done"], ""), ("launch", "Launch date", ["date"], "")]
    rows += [("own-" + p["id"], p["name"], [p["id"]], "") for p in points if p["id"].startswith("own")]

    out = []
    for id, name, needs, note in rows:
        needs = [n for n in needs if n in by]
        waits = [n for n in needs if by[n]["label"] != CONFIRMED]
        state = "Not needed" if note == "Not needed" else "Wait" if waits else "Ready"
        out.append({"id": id, "name": name, "needs": needs, "waits": waits, "state": state, "note": "" if note == "Not needed" else note})
    return out


def holds_up(points):
    """{point id: how many waiting tasks need it}"""
    count = {p["id"]: 0 for p in points}
    for t in tasks(points):
        for i in t["waits"]:
            count[i] += 1
    return count


def ask_order(points):
    """Open points, the one that holds up the most tasks first."""
    count = holds_up(points)
    rank = {i: n for n, i in enumerate(ORDER)}
    return sorted((p["id"] for p in points if p["label"] != CONFIRMED and p["question"]), key=lambda i: (-count[i], rank.get(i, 50)))
