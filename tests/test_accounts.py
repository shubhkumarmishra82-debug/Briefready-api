from datetime import timedelta

import pytest
from conftest import COACHING
from fastapi.testclient import TestClient

from app import accounts, main, store

ME = {"username": "Shubh_1", "password": "a good test password"}


def other():
    return TestClient(main.app)


def new(c):
    return {"x-key": c.post("/api/briefs", json={"message": COACHING}).json()["key"]}


def test_sign_up_save_and_open_on_another_device(web):
    assert web.get("/api/me").json() == {"name": None}
    assert web.post("/api/signup", json=ME).json() == {"name": "shubh_1"}
    key = new(web)
    assert [b["key"] for b in web.get("/api/me/briefs").json()] == [key["x-key"]]
    phone = other()
    assert phone.get("/api/me/briefs").status_code == 401
    assert phone.post("/api/signin", json=ME).status_code == 200
    row = phone.get("/api/me/briefs").json()[0]
    assert (row["title"], row["state"], row["ready"], row["tasks"]) == ("Website for my coaching classes", "Not sent yet", 1, 8)
    assert phone.get("/api/brief", headers={"x-key": row["key"]}).status_code == 200


def test_everything_still_works_without_an_account(web):
    key = new(web)
    assert web.get("/api/brief", headers=key).status_code == 200


def test_a_brief_made_before_signing_in_can_be_saved_once(web):
    key = new(web)
    assert web.post("/api/me/briefs", headers=key).status_code == 401
    web.post("/api/signup", json=ME)
    for _ in range(2):
        assert web.post("/api/me/briefs", headers=key).status_code == 200
    assert len(web.get("/api/me/briefs").json()) == 1
    assert web.post("/api/me/briefs", headers={"x-key": "x" * 32}).status_code == 404


def test_people_see_only_their_own_briefs(web):
    web.post("/api/signup", json=ME)
    new(web)
    b = other()
    b.post("/api/signup", json={"username": "someone", "password": "another password"})
    assert b.get("/api/me/briefs").json() == []


@pytest.mark.parametrize("name, password", [("ab", "long enough"), ("has space", "long enough"), ("<script>", "long enough"), ("goodname", "short"), ("goodname", "GoodName"), ("goodname", "x" * 129), ("", "long enough")])
def test_bad_sign_ups(web, name, password):
    r = web.post("/api/signup", json={"username": name, "password": password})
    assert r.status_code in (409, 422) and isinstance(r.json()["detail"], str) and web.get("/api/me").json() == {"name": None}


def test_a_name_can_be_used_once(web):
    web.post("/api/signup", json=ME)
    assert other().post("/api/signup", json=ME | {"username": "SHUBH_1"}).status_code == 409


def test_wrong_password_and_unknown_name_look_the_same(web):
    web.post("/api/signup", json=ME)
    a = other().post("/api/signin", json=ME | {"password": "wrong one"})
    b = other().post("/api/signin", json=ME | {"username": "nobody"})
    assert a.status_code == b.status_code == 409 and a.json() == b.json()


def test_guessing_is_limited(web):
    codes = [web.post("/api/signin", json=ME).status_code for _ in range(11)]
    assert codes[-1] == 429 and 429 not in codes[:10]


def test_sign_out_ends_the_session_on_the_server(web):
    web.post("/api/signup", json=ME)
    code = web.cookies.get(accounts.COOKIE)
    web.post("/api/signout")
    assert other().get("/api/me", headers={"cookie": f"{accounts.COOKIE}={code}"}).json() == {"name": None}


def test_old_sessions_end(web):
    web.post("/api/signup", json=ME)
    with store.engine.begin() as c:
        c.execute(accounts.sessions.update().values(until=store.now() - timedelta(seconds=1)))
    assert web.get("/api/me").json() == {"name": None}


def test_nothing_secret_is_stored(web):
    web.post("/api/signup", json=ME)
    with store.engine.connect() as c:
        rows = str(c.execute(accounts.users.select()).all()) + str(c.execute(accounts.sessions.select()).all())
    assert ME["password"] not in rows and web.cookies.get(accounts.COOKIE) not in rows


def test_cookie_is_protected(web, monkeypatch):
    monkeypatch.setenv("PROXY_KEY", "secret")
    r = web.post("/api/signup", json=ME, headers={"x-proxy-key": "secret"})
    c = r.headers["set-cookie"].lower()
    assert "httponly" in c and "secure" in c and "samesite=lax" in c


def test_other_websites_cannot_use_a_sign_in(web):
    web.post("/api/signup", json=ME)
    assert web.post("/api/signout", headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert web.get("/api/me").json() == {"name": "shubh_1"}


def test_closing_an_account(web):
    web.post("/api/signup", json=ME)
    key = new(web)
    assert web.post("/api/me/close", json={"password": "wrong"}).status_code == 409
    assert web.post("/api/me/close", json={"password": ME["password"]}).status_code == 200
    assert web.get("/api/me").json() == {"name": None} and web.get("/api/brief", headers=key).status_code == 404
    assert web.post("/api/signin", json=ME).status_code == 409


def test_deleting_a_brief_removes_it_from_the_account(web):
    web.post("/api/signup", json=ME)
    web.delete("/api/brief", headers=new(web))
    assert web.get("/api/me/briefs").json() == []
