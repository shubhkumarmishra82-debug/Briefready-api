from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta

import pytest
from conftest import COACHING

from app import ai, main, store


@pytest.fixture
def owner(web):
    return {"x-key": web.post("/api/briefs", json={"message": COACHING}).json()["key"]}


def sent(web, owner, ids=None):
    b = web.post("/api/brief/send", json={"ids": ids}, headers=owner).json()
    return {"x-key": b["link"]["key"]}


def test_whole_journey(web, owner):
    b = web.get("/api/brief", headers=owner).json()
    assert b["link"] is None and len(b["tasks"]) == 8 and b["message"] == COACHING
    client = sent(web, owner)
    page = web.get("/api/client", headers=client).json()
    assert [q["id"] for q in page["questions"]][:2] == ["pay", "files"] and "message" not in page and "points" not in page
    for id, body in {"pay": {"choice": "b"}, "files": {"choice": "a"}, "size": {"choice": "a"}, "text": {"choice": "client"}, "date": {"choice": "nodate"}}.items():
        r = web.post("/api/client/answer", json={"id": id} | body, headers=client)
        assert r.status_code == 200, r.text
    page = r.json()
    assert page["questions"] == [] and page["answered"] == 5
    assert web.post("/api/client/agree", json={"seen": page["seen"]}, headers=client).json()["agreed"] == {"client": True, "freelancer": False}
    b = web.post("/api/brief/agree", json={"seen": page["seen"]}, headers=owner).json()
    assert b["agreed"] == {"client": True, "freelancer": True} and [v["number"] for v in b["versions"]] == [1]
    assert "Pay on the website" in b["text"]
    b = web.patch("/api/brief/points/budget", json={"note": "₹15,000"}, headers=owner).json()
    assert b["agreed"] == {"client": False, "freelancer": False} and len(b["versions"]) == 1
    web.post("/api/client/agree", json={"seen": b["seen"]}, headers=client)
    b = web.post("/api/brief/agree", json={"seen": b["seen"]}, headers=owner).json()
    assert [v["number"] for v in b["versions"]] == [2, 1]


def test_keys_do_not_open_the_wrong_page(web, owner):
    client = sent(web, owner)
    assert web.get("/api/brief", headers=client).status_code == 404
    assert web.get("/api/client", headers=owner).status_code == 404
    for bad in ("", "x", "a" * 32, "' or 1=1 --aaaaaaaaaaaaaa"):
        assert web.get("/api/brief", headers={"x-key": bad}).status_code == 404
    assert web.get("/api/brief").status_code == 422


def test_keys_are_not_stored(web, owner):
    client = sent(web, owner)
    with store.engine.connect() as c:
        everything = str(c.execute(store.briefs.select()).mappings().all())
    assert owner["x-key"] not in everything and client["x-key"] not in everything


def test_link_ends_and_can_be_stopped(web, owner):
    client = sent(web, owner)
    assert web.post("/api/brief/stop", headers=owner).json()["link"] is None
    assert web.get("/api/client", headers=client).status_code == 404
    fresh = sent(web, owner)
    assert fresh != client and web.get("/api/client", headers=client).status_code == 404 and web.get("/api/client", headers=fresh).status_code == 200
    with store.engine.begin() as c:
        c.execute(store.briefs.update().values(link_until=store.now() - timedelta(seconds=1)))
    assert web.get("/api/client", headers=fresh).status_code == 404


def test_sending_again_keeps_the_same_link(web, owner):
    client = sent(web, owner)
    web.post("/api/client/answer", json={"id": "pay", "choice": "a"}, headers=client)
    assert sent(web, owner, ["budget"]) == client


def test_answers_at_the_same_moment_are_all_kept(web, owner):
    client = sent(web, owner)
    answers = [{"id": "pay", "choice": "a"}, {"id": "files", "choice": "b"}, {"id": "size", "choice": "b"}, {"id": "text", "choice": "developer"}, {"id": "date", "choice": "nodate"}]
    with ThreadPoolExecutor(5) as pool:
        codes = list(pool.map(lambda a: web.post("/api/client/answer", json=a, headers=client).status_code, answers))
    assert codes == [200] * 5
    assert web.get("/api/client", headers=client).json()["answered"] == 5


def test_unchanged_brief_is_a_small_reply(web, owner):
    rev = web.get("/api/brief", headers=owner).json()["rev"]
    assert web.get(f"/api/brief?rev={rev}", headers=owner).json() == {"same": True}


def test_delete(web, owner):
    client = sent(web, owner)
    assert web.delete("/api/brief", headers=owner).status_code == 204
    assert web.get("/api/brief", headers=owner).status_code == 404 and web.get("/api/client", headers=client).status_code == 404


@pytest.mark.parametrize("message", ["", "short", " " * 50, "x" * 8001])
def test_bad_messages(web, message):
    r = web.post("/api/briefs", json={"message": message})
    assert r.status_code == 422 and isinstance(r.json()["detail"], str)


def test_limits(web):
    codes = [web.post("/api/briefs", json={"message": COACHING}).status_code for _ in range(16)]
    assert codes == [201] * 15 + [429]


def test_only_our_website_may_call(web, monkeypatch):
    monkeypatch.setenv("PROXY_KEY", "secret")
    assert web.get("/api/cards").status_code == 404
    assert web.get("/api/cards", headers={"x-proxy-key": "secret"}).status_code == 200
    assert web.get("/api/health").status_code == 200


def test_ai_step(web, monkeypatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test")
    m = "Parents want the fees thing on the site for my tuition"
    monkeypatch.setattr(ai, "ask", lambda message: ai.places(message, [{"topic": "pay", "words": "fees thing on the site"}]))
    key = {"x-key": web.post("/api/briefs", json={"message": m}).json()["key"]}
    b = web.get("/api/brief", headers=key).json()
    assert b["ai"] == "done" and any(p["id"] == "pay" and p["label"] == "Unclear" for p in b["points"])

    def broken(_):
        raise RuntimeError
    monkeypatch.setattr(ai, "ask", broken)
    key = {"x-key": web.post("/api/briefs", json={"message": m}).json()["key"]}
    b = web.get("/api/brief", headers=key).json()
    assert b["ai"] == "failed" and b["tasks"]  # the brief still works


def test_cards_for_the_library_page(web):
    c = web.get("/api/cards").json()
    assert len(c) == 12 and set(c[0]) == {"id", "name", "question", "words", "a", "b"}
    assert main.CARDS
