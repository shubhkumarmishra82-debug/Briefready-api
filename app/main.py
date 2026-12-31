"""BriefReady API for the CodeOfDuty entry. The website passes every /api request here."""
import hmac
import logging
import os
import re
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from datetime import timedelta
from typing import Annotated, Literal, Optional

from fastapi import BackgroundTasks, Cookie, FastAPI, Header, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, StringConstraints

from . import accounts, ai, brief, store
from .checks import CARDS

log = logging.getLogger("briefready")


@asynccontextmanager
async def life(app):
    store.setup()
    yield


app = FastAPI(title="BriefReady cards", lifespan=life, docs_url=None, redoc_url=None, openapi_url=None)

# ---------- who may call, and how often ----------
LIMITS = [("POST", re.compile(r"/api/(signin|signup|me/close)"), 10, 300), ("POST", re.compile(r"/api/briefs"), 15, 60), ("*", re.compile(r"/api/client.*"), 90, 60), ("*", re.compile(r"/api/.*"), 240, 60)]
_calls = defaultdict(deque)


def too_many(method, path, who):
    t = time.monotonic()
    for n, (m, rx, most, seconds) in enumerate(LIMITS):
        if m in ("*", method) and rx.fullmatch(path):
            q = _calls[n, who]
            while q and t - q[0] > seconds:
                q.popleft()
            if len(q) >= most:
                return True
            q.append(t)
    if len(_calls) > 5000:
        for k in [k for k, q in _calls.items() if not q or t - q[-1] > 120]:
            del _calls[k]
    return False


@app.middleware("http")
async def door(request: Request, call_next):
    key, path = os.getenv("PROXY_KEY", "").strip(), request.url.path
    if path != "/api/health":
        if key and not hmac.compare_digest(request.headers.get("x-proxy-key", "").encode(), key.encode()):
            return JSONResponse({"detail": "Not found"}, 404)
        who = (request.headers.get("x-real-ip") if key else None) or (request.client.host if request.client else "?")
        if too_many(request.method, path, who):
            return JSONResponse({"detail": "Too many requests. Please wait a minute and try again."}, 429)
        if int(request.headers.get("content-length") or 0) > 60_000:
            return JSONResponse({"detail": "That is too long."}, 413)
        # a page on another website must not be able to use someone's sign-in
        if request.method != "GET" and request.headers.get("sec-fetch-site", "same-origin") not in ("same-origin", "none"):
            return JSONResponse({"detail": "This request came from another website."}, 403)
    r = await call_next(request)
    r.headers["Cache-Control"] = "no-store"
    r.headers["X-Content-Type-Options"] = "nosniff"
    return r


@app.exception_handler(brief.Refused)
async def _refused(_, e):
    return JSONResponse({"detail": str(e)}, 409)


@app.exception_handler(store.Gone)
async def _gone(_, e):
    return JSONResponse({"detail": "This link does not open a brief. It may have ended, or a part of it is missing."}, 404)


@app.exception_handler(accounts.NotSignedIn)
async def _stranger(_, e):
    return JSONResponse({"detail": "Please sign in first."}, 401)


@app.exception_handler(RequestValidationError)
async def _invalid(_, e):
    return JSONResponse({"detail": "Please check what you typed. It may be empty or too long."}, 422)


# ---------- what people may send ----------
def typed(low, high):
    return Annotated[str, StringConstraints(strip_whitespace=True, min_length=low, max_length=high)]


class NewBrief(BaseModel):
    message: typed(10, 8000)


class Title(BaseModel):
    title: typed(1, 100)


class Send(BaseModel):
    ids: Optional[list[str]] = Field(None, max_length=10)


class Edit(BaseModel):
    name: Optional[typed(1, 80)] = None
    question: Optional[typed(1, 200)] = None
    note: Optional[typed(0, 600)] = None


class Own(BaseModel):
    name: typed(1, 80)
    question: typed(3, 200)


class Again(BaseModel):
    question: typed(0, 200) = ""


class Answer(BaseModel):
    id: str = Field(max_length=20)
    choice: Literal["", "a", "b", "none", "undecided", "nodate", "client", "developer"] = ""
    text: typed(0, 600) = ""


class Agree(BaseModel):
    seen: str = Field(max_length=20)


class Login(BaseModel):
    username: typed(1, 60)
    password: str = Field(min_length=1, max_length=128)


class Password(BaseModel):
    password: str = Field(min_length=1, max_length=128)


Key = Annotated[str, Header(alias="x-key", max_length=80)]
Session = Annotated[Optional[str], Cookie(alias=accounts.COOKIE)]


# ---------- everyone ----------
@app.get("/api/health")
def health():
    try:
        store.alive()
        ok = True
    except Exception:
        log.exception("database")
        ok = False
    return JSONResponse({"ok": ok, "database": store.engine.dialect.name, "ai": ai.on(), "cards": len(CARDS)}, 200 if ok else 503)


@app.get("/api/cards")
def cards():
    return [{k: c[k] for k in ("id", "name", "question", "words")} | {s: {"title": c[s]["title"], "text": c[s]["text"]} for s in "ab"} for c in CARDS]


# ---------- accounts, only for people who want one ----------
def enter(user, r):
    r.set_cookie(accounts.COOKIE, accounts.start(user), max_age=accounts.DAYS * 86400, httponly=True, samesite="lax", secure=bool(os.getenv("PROXY_KEY")), path="/api")


@app.post("/api/signup", status_code=201)
def signup(body: Login, r: Response):
    enter(accounts.sign_up(body.username, body.password), r)
    return {"name": body.username.lower()}


@app.post("/api/signin")
def signin(body: Login, r: Response):
    enter(accounts.sign_in(body.username, body.password), r)
    return {"name": body.username.lower()}


@app.post("/api/signout")
def signout(r: Response, session: Session = None):
    accounts.stop(session)
    r.delete_cookie(accounts.COOKIE, path="/api")
    return {"name": None}


@app.get("/api/me")
def me(session: Session = None):
    user = accounts.who(session)
    return {"name": user["name"] if user else None}


@app.get("/api/me/briefs")
def my_briefs(session: Session = None):
    return accounts.listed(accounts.member(session)["id"])


@app.post("/api/me/briefs")
def keep(x_key: Key, session: Session = None):
    accounts.save(accounts.member(session)["id"], x_key)
    return {"saved": True}


@app.post("/api/me/close")
def close(body: Password, r: Response, session: Session = None):
    accounts.close(accounts.member(session)["id"], body.password)
    r.delete_cookie(accounts.COOKIE, path="/api")
    return {"name": None}


# ---------- the freelancer ----------
def show(key, row=None):
    row = row or store.load(key)
    on = bool(row["client"] and row["link_until"] and store.aware(row["link_until"]) > store.now())
    return brief.owner_view(row["doc"]) | {"rev": row["rev"], "versions": store.saved(row["id"]),
                                           "link": {"key": store.client_key(key, row["link_no"]), "until": store.aware(row["link_until"]).isoformat()} if on else None}


def act(key, work, **columns):
    store.change(key, "owner", work, **columns)
    return show(key)


def ai_step(key, message):
    try:
        places = ai.ask(message)

        def join(doc):
            doc["ai"] = "done"
            brief.add_ai_points(doc, places)
    except Exception as e:
        log.warning("AI step failed: %s", type(e).__name__)

        def join(doc):
            doc["ai"] = "failed"
    try:
        store.change(key, "owner", join)
    except store.Gone:
        pass


@app.post("/api/briefs", status_code=201)
def create(body: NewBrief, later: BackgroundTasks, session: Session = None):
    doc = brief.new(body.message)
    if ai.on():
        doc["ai"] = "working"
    key = store.create(doc)
    if user := accounts.who(session):
        try:
            accounts.save(user["id"], key)
        except brief.Refused:
            pass  # the account is full, but the private link still works
    if ai.on():
        later.add_task(ai_step, key, body.message)
    return {"key": key}


@app.get("/api/brief")
def one(x_key: Key, rev: int = 0):
    row = store.load(x_key)
    return {"same": True} if rev == row["rev"] else show(x_key, row)


@app.put("/api/brief/title")
def title(body: Title, x_key: Key):
    return act(x_key, lambda d: d.update(title=body.title))


@app.post("/api/brief/send")
def send(body: Send, x_key: Key):
    def number(row):
        return row["link_no"] if row["client"] else row["link_no"] + 1
    return act(x_key, lambda d: brief.send(d, body.ids), link_no=number, client=lambda row: store.hashed(store.client_key(x_key, number(row))),
               link_until=store.now() + timedelta(days=store.LINK_DAYS))


@app.post("/api/brief/stop")
def stop(x_key: Key):
    return act(x_key, lambda d: None, client=None, link_until=None)


@app.post("/api/brief/points", status_code=201)
def add(body: Own, x_key: Key):
    return act(x_key, lambda d: brief.add(d, body.name, body.question))


@app.patch("/api/brief/points/{id}")
def edit(id: str, body: Edit, x_key: Key):
    return act(x_key, lambda d: brief.edit(d, id, body.name, body.question, body.note))


@app.delete("/api/brief/points/{id}")
def drop(id: str, x_key: Key):
    return act(x_key, lambda d: brief.remove(d, id))


@app.post("/api/brief/points/{id}/accept")
def accept(id: str, x_key: Key):
    return act(x_key, lambda d: brief.accept(d, id))


@app.post("/api/brief/points/{id}/again")
def again(id: str, body: Again, x_key: Key):
    return act(x_key, lambda d: brief.ask_again(d, id, body.question))


def agreeing(who, seen):
    return lambda d: brief.lines(d) if brief.agree(d, who, seen) else None


@app.post("/api/brief/agree")
def owner_agrees(body: Agree, x_key: Key):
    return act(x_key, agreeing("freelancer", body.seen))


@app.delete("/api/brief", status_code=204)
def delete(x_key: Key):
    store.remove(x_key)


# ---------- the client ----------
def show_client(key, row=None):
    row = row or store.load(key, "client")
    return brief.client_view(row["doc"]) | {"rev": row["rev"], "versions": store.saved(row["id"])}


@app.get("/api/client")
def client(x_key: Key, rev: int = 0):
    row = store.load(x_key, "client")
    return {"same": True} if rev == row["rev"] else show_client(x_key, row)


@app.post("/api/client/answer")
def answer(body: Answer, x_key: Key):
    store.change(x_key, "client", lambda d: brief.answer(d, body.id, body.choice, body.text))
    return show_client(x_key)


@app.post("/api/client/agree")
def client_agrees(body: Agree, x_key: Key):
    store.change(x_key, "client", agreeing("client", body.seen))
    return show_client(x_key)
