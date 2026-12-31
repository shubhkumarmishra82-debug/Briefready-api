"""Optional accounts, so a freelancer can find their briefs on another device. Clients never need one.

Passwords are never stored, only a slow scrypt hash with its own salt. The browser gets a random session
code in a cookie that scripts cannot read, and the database keeps only a hash of that code.
"""
import hashlib
import hmac
import re
import secrets
from datetime import timedelta

from sqlalchemy import Column, ForeignKey, Integer, String, Table, UniqueConstraint, delete, insert, select
from sqlalchemy.exc import IntegrityError

from .board import tasks
from .brief import Refused, both_agree
from .store import Gone, Time, aware, briefs, engine, hashed, meta, now

COOKIE, DAYS, MOST = "briefready_cards_session", 14, 100
NAME = re.compile(r"[a-z0-9][a-z0-9_]{2,29}")

users = Table("cards_users", meta, Column("id", Integer, primary_key=True), Column("name", String(30), unique=True, nullable=False), Column("password", String(200), nullable=False), Column("created_at", Time, nullable=False))
sessions = Table("cards_sessions", meta, Column("code", String(64), primary_key=True), Column("user", ForeignKey("cards_users.id", ondelete="CASCADE"), nullable=False, index=True), Column("until", Time, nullable=False))
# The private key of a saved brief is kept here, because an account has to be able to open it
saved = Table("cards_saved", meta, Column("id", Integer, primary_key=True), Column("user", ForeignKey("cards_users.id", ondelete="CASCADE"), nullable=False, index=True),
              Column("brief", ForeignKey("cards_briefs.id", ondelete="CASCADE"), nullable=False), Column("key", String(80), nullable=False), UniqueConstraint("user", "brief"))


class NotSignedIn(Exception):
    pass


def scramble(password, salt):
    return hashlib.scrypt(password.encode(), salt=salt, n=2 ** 14, r=8, p=1, dklen=32).hex()


def lock(password):
    salt = secrets.token_bytes(16)
    return salt.hex() + "$" + scramble(password, salt)


def fits(password, stored):
    salt, _, want = stored.partition("$")
    return hmac.compare_digest(scramble(password, bytes.fromhex(salt)), want)


NOBODY = lock(secrets.token_hex(8))  # checked for unknown names too, so both answers take the same time


def sign_up(name, password):
    name = name.lower()
    if not NAME.fullmatch(name):
        raise Refused("Use 3 to 30 letters, numbers or _ for the username.")
    if len(password) < 8:
        raise Refused("Use at least 8 characters for the password.")
    if password.lower() == name:
        raise Refused("The password cannot be the same as the username.")
    try:
        with engine.begin() as c:
            return c.execute(insert(users).values(name=name, password=lock(password), created_at=now())).inserted_primary_key[0]
    except IntegrityError:
        raise Refused("This username is taken. Please choose another one.") from None


def sign_in(name, password):
    with engine.connect() as c:
        user = c.execute(select(users).where(users.c.name == name.lower())).mappings().first()
    ok = fits(password, user["password"] if user else NOBODY)
    if not user or not ok:
        raise Refused("The username or password is not correct.")
    return user["id"]


def start(user):
    code = secrets.token_urlsafe(32)
    with engine.begin() as c:
        c.execute(delete(sessions).where(sessions.c.until < now()))
        c.execute(insert(sessions).values(code=hashed(code), user=user, until=now() + timedelta(days=DAYS)))
    return code


def stop(code):
    with engine.begin() as c:
        c.execute(delete(sessions).where(sessions.c.code == hashed(code or "")))


def who(code):
    if not code:
        return None
    with engine.connect() as c:
        row = c.execute(select(users.c.id, users.c.name, sessions.c.until).join(sessions, sessions.c.user == users.c.id).where(sessions.c.code == hashed(code))).mappings().first()
    return dict(row) if row and aware(row["until"]) > now() else None


def member(code):
    user = who(code)
    if not user:
        raise NotSignedIn
    return user


def save(user, key):
    with engine.begin() as c:
        row = c.execute(select(briefs.c.id).where(briefs.c.owner == hashed(key))).first()
        if not row:
            raise Gone
        mine = c.execute(select(saved.c.brief).where(saved.c.user == user)).scalars().all()
        if row.id in mine:
            return
        if len(mine) >= MOST:
            raise Refused(f"Your account already has {MOST} briefs. Delete an old one first.")
        c.execute(insert(saved).values(user=user, brief=row.id, key=key))


def listed(user):
    with engine.connect() as c:
        rows = c.execute(select(saved.c.key, briefs.c.doc, briefs.c.updated_at).join(briefs, briefs.c.id == saved.c.brief).where(saved.c.user == user).order_by(briefs.c.updated_at.desc())).mappings().all()
    out = []
    for r in rows:
        points, board = r["doc"]["points"], [t for t in tasks(r["doc"]["points"]) if t["state"] != "Not needed"]
        waits, asked = sum(p["asked"] and not p["answered"] for p in points), sum(p["asked"] for p in points)
        state = "Agreed" if both_agree(r["doc"]) else "Waiting for the client" if waits else "Answers are in" if asked else "Not sent yet"
        out.append({"key": r["key"], "title": r["doc"]["title"], "state": state, "ready": sum(t["state"] == "Ready" for t in board), "tasks": len(board), "updated_at": aware(r["updated_at"]).isoformat()})
    return out


def close(user, password):
    """Delete the account with its briefs. Asks for the password again, so an open laptop is not enough."""
    with engine.begin() as c:
        row = c.execute(select(users.c.password).where(users.c.id == user)).first()
        if not row or not fits(password, row.password):
            raise Refused("The password is not correct.")
        c.execute(delete(briefs).where(briefs.c.id.in_(select(saved.c.brief).where(saved.c.user == user))))
        c.execute(delete(users).where(users.c.id == user))
