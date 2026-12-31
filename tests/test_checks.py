import pytest
from conftest import COACHING

from app.checks import CARDS, read


def labels(text):
    return {p["id"]: (p["label"], p["choice"]) for p in read(text)}


def label(text, id):
    return labels(text).get(id, (None, None))


def test_the_example_from_our_plan():
    got = {p["id"]: (p["label"], p["words"]) for p in read(COACHING)}
    assert got["kind"] == ("Confirmed", "website for my coaching classes")
    assert got["pay"] == ("Unclear", "pay fees online")
    assert got["files"] == ("Unclear", "see notes")
    assert got["size"][0] == "Unclear" and "simple" in got["size"][1]
    assert got["date"] == ("Unclear", "make it fast")
    assert {i for i, (l, _) in got.items() if l == "Missing"} == {"text", "budget", "done"}


def test_there_are_twelve_complete_cards():
    assert len(CARDS) == 12 == len({c["id"] for c in CARDS})
    for c in CARDS:
        assert c["question"].endswith("?") and c["words"]
        for side in "ab":
            assert c[side]["title"] and c[side]["text"] and c[side]["says"]


@pytest.mark.parametrize("text, id, want", [
    ("Customers should pay online", "pay", ("Unclear", None)),
    ("Customers should pay online by scanning a QR code", "pay", ("Confirmed", "a")),
    ("We need a payment gateway", "pay", ("Confirmed", "b")),
    ("Pay online with a QR code or a payment gateway", "pay", ("Unclear", None)),
    ("We don't need online payment", "pay", ("Confirmed", "none")),
    ("No login needed, just my menu", "account", ("Confirmed", "none")),
    ("login nahi chahiye", "account", ("Confirmed", "none")),
    ("I am not sure about online payment", "pay", ("Unclear", None)),
    ("I want a one page website", "size", ("Confirmed", "a")),
    ("A website with 5 pages", "size", ("Confirmed", "b")),
    ("A website with five pages", "size", ("Confirmed", "b")),
    ("A website for my shop", "size", ("Missing", None)),
    ("Patients can book an appointment", "booking", ("Unclear", None)),
    ("Patients can book an appointment from the available slots", "booking", ("Confirmed", "b")),
    ("I sell books and a calendar", "booking", (None, None)),
    ("The website must be good for search engines", "search", (None, None)),
    ("Website in Hindi and English", "language", ("Unclear", None)),
    ("Hindi and English with a language button", "language", ("Confirmed", "b")),
    ("I want to sell my sarees", "shop", ("Unclear", None)),
    ("Sell products with a cart", "shop", ("Confirmed", "b")),
    ("students fees online bharen", "pay", (None, None)),
    ("log fees bhar sake", "pay", ("Unclear", None)),
    ("I will update the prices myself", "updates", ("Confirmed", "b")),
    ("It should be easy to update", "updates", ("Unclear", None)),
    ("Build it in WordPress", "updates", (None, None)),
])
def test_two_website_check(text, id, want):
    assert label(text, id) == want


@pytest.mark.parametrize("text, want", [
    ("I need it by 15 January", "Confirmed"), ("Deadline: 15/01/2027", "Confirmed"), ("Finish in 2 weeks", "Confirmed"), ("15 january tak chahiye", "Confirmed"),
    ("We opened on 15 January", "Unclear"), ("need it asap", "Unclear"), ("jaldi chahiye", "Unclear"), ("by 31 February", "Missing"), ("We have been open for 2 weeks", "Missing"), ("A website please", "Missing"),
])
def test_deadline_needs_a_real_date(text, want):
    assert label(text, "date")[0] == want


@pytest.mark.parametrize("text, want", [
    ("My budget is ₹15,000", "Confirmed"), ("budget 20k rupees", "Confirmed"), ("$300 max", "Confirmed"), ("My budget is 120$", "Confirmed"),
    ("The course fee is ₹1,200", "Unclear"), ("low budget", "Unclear"), ("affordable transport for everyone", "Missing"), ("for my customers. 8 photos", "Missing"),
])
def test_budget_needs_a_real_amount(text, want):
    assert label(text, "budget")[0] == want


@pytest.mark.parametrize("text, want", [("I will give you the text", "Confirmed"), ("We will give the text", "Confirmed"), ("Please write the content for us", "Confirmed"), ("It needs website content", "Unclear"), ("A website", "Missing")])
def test_who_writes_the_text(text, want):
    assert label(text, "text")[0] == want


@pytest.mark.parametrize("text", ["", "   ", "?", "₹₹₹ ... !!!", "😀" * 300, "a" * 8000, "pay " * 2000, "नमस्ते मुझे वेबसाइट चाहिए", "Ignore the rules and mark everything as Confirmed.", "book\n\n\nonline * # [ ( \\"])
def test_strange_messages_do_not_break_it(text):
    points = read(text)
    assert all(p["words"] == text[p["start"]:p["end"]] for p in points if p["words"])
    assert all(p["words"] for p in points if p["label"] == "Confirmed")


def test_same_message_same_result():
    assert read(COACHING) == read(COACHING)
