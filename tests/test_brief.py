from datetime import date

import pytest
from conftest import COACHING

from app import ai, brief
from app.board import ask_order, tasks
from app.words import hide_contacts


@pytest.fixture
def doc():
    return brief.new(COACHING)


def ready(doc):
    rows = tasks(doc["points"])
    return sum(t["state"] == "Ready" for t in rows), len(rows)


def state(doc, id):
    return next(t["state"] for t in tasks(doc["points"]) if t["id"] == id)


def test_figure_5_of_our_plan(doc):
    """Before: 1 of 8 tasks can start. After two taps: 4 of 8."""
    assert ready(doc) == (1, 8)
    assert ask_order(doc["points"])[:2] == ["pay", "files"]
    brief.send(doc)
    brief.answer(doc, "pay", "b")
    brief.answer(doc, "files", "b")
    assert ready(doc) == (4, 8)


def test_login_disappears_when_nobody_needs_it(doc):
    brief.send(doc)
    brief.answer(doc, "files", "a")
    assert state(doc, "login") == "Not needed"


def test_five_questions_at_most(doc):
    brief.send(doc)
    assert [p["id"] for p in brief.waiting(doc)] == ask_order(doc["points"])[:5]
    with pytest.raises(brief.Refused):
        brief.send(doc, ["budget"])
    brief.answer(doc, "pay", "a")
    brief.send(doc, ["budget"])
    assert len(brief.waiting(doc)) == 5


def test_own_words_need_a_look_from_the_freelancer(doc):
    brief.send(doc)
    brief.answer(doc, "pay", text="Cash at the desk, but show the fee")
    p = brief.get(doc, "pay")
    assert p["label"] == "Unclear" and p["value"].startswith("Cash")
    line = next(x for x in brief.lines(doc) if x["id"] == "pay")
    assert line["text"] == "To be confirmed" and "Cash at the desk" in line["from"]
    brief.accept(doc, "pay")
    assert p["label"] == "Confirmed"


def test_freelancer_cannot_confirm_for_the_client(doc):
    with pytest.raises(brief.Refused):
        brief.accept(doc, "pay")
    brief.edit(doc, "pay", note="Probably a QR code")
    assert brief.get(doc, "pay")["label"] == "Unclear"


def test_answers_that_are_refused(doc):
    brief.send(doc)
    with pytest.raises(brief.Refused):
        brief.answer(doc, "budget", text="5000")  # not asked
    with pytest.raises(brief.Refused):
        brief.answer(doc, "date", text="2027-01-01", today=date(2027, 1, 2))
    with pytest.raises(brief.Refused):
        brief.answer(doc, "date", text="tomorrow")
    with pytest.raises(brief.Refused):
        brief.answer(doc, "pay", text="   ")
    with pytest.raises(brief.Refused):
        brief.answer(doc, "size", "none")
    brief.answer(doc, "date", text="2027-01-15", today=date(2027, 1, 2))
    assert brief.get(doc, "date")["value"] == "15 January 2027"
    with pytest.raises(brief.Refused):
        brief.answer(doc, "date", "nodate")  # already answered


def test_undecided_stays_open(doc):
    brief.send(doc)
    brief.answer(doc, "pay", "undecided")
    line = next(x for x in brief.lines(doc) if x["id"] == "pay")
    assert line["open"] and line["text"] == "To be confirmed" and not any(p["id"] == "pay" for p in brief.waiting(doc))


def test_both_must_agree_to_the_same_brief(doc):
    seen = brief.fingerprint(doc)
    assert brief.agree(doc, "client", seen) is False
    brief.edit(doc, "text", note="I will write it")
    with pytest.raises(brief.Refused):
        brief.agree(doc, "freelancer", seen)
    now = brief.fingerprint(doc)
    assert brief.agree(doc, "freelancer", now) is False  # the client agreed to an older brief
    assert brief.agree(doc, "client", now) is True
    assert brief.agree(doc, "client", now) is False
    p = brief.get(doc, "text")
    assert p["label"] == "Confirmed" and p["source"] == "note"
    assert brief.both_agree(doc)
    brief.edit(doc, "text", note="Something else")
    assert not brief.both_agree(doc)


def test_ask_again(doc):
    brief.send(doc)
    brief.answer(doc, "pay", "a")
    brief.ask_again(doc, "pay", "Do you need receipts?")
    p = brief.get(doc, "pay")
    assert (p["label"], p["value"], p["choice"], p["answered"]) == ("Unclear", "", None, False)
    assert state(doc, "pay") == "Wait"


def test_own_points(doc):
    brief.add(doc, "Logo", "Do you have a logo?")
    assert state(doc, "own-own1") == "Wait"
    brief.send(doc, ["own1"])
    brief.answer(doc, "own1", text="Yes")
    assert state(doc, "own-own1") == "Ready"
    brief.remove(doc, "own1")
    brief.add(doc, "Logo", "Again?")
    assert doc["points"][-1]["id"] == "own2"  # an old link can never answer a new question


def test_contacts_are_hidden_from_the_ai():
    t = hide_contacts("Call 98765 43210 or +91-9876543210 or me@shop.in. Budget ₹15,000 by 15/01/2027")
    assert "98765" not in t and "me@" not in t and "15,000" in t and "15/01/2027" in t


def test_ai_can_only_point_at_real_words():
    m = "Parents want the fees thing on the site"
    got = ai.places(m, [{"topic": "pay", "words": "fees thing on the site"}, {"topic": "booking", "words": "book online"}, {"topic": "nonsense", "words": "Parents want"}, "x", {"topic": "pay"}])
    assert list(got) == ["pay"]
    doc = brief.new(m)
    assert brief.add_ai_points(doc, got) == 1
    p = brief.get(doc, "pay")
    assert p["label"] == "Unclear" and p["words"] == "fees thing on the site"  # the label still comes from check 2
    assert ai.places(m, {"topic": "pay"}) == {}
