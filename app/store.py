"""Storage. SQLite on a laptop, PostgreSQL online (set DATABASE_URL).

There are no accounts. A brief opens with a long private key, and only a hash of that key is stored.
The client's key is made from the freelancer's key, so it never needs to be stored either.
"""
import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import JSON, Column, DateTime, ForeignKey, Integer, MetaData, String, Table, create_engine, delete, event, insert, select, text, update

LINK_DAYS, KEEP_DAYS = 14, 90


def address():
    url = (os.getenv("DATABASE_URL") or "sqlite:///briefready.db").strip().strip("'\"")
    for start in ("postgres://", "postgresql://"):
        if url.startswith(start):
            return "postgresql+psycopg://" + url[len(start):]
    return url


SQLITE = address().startswith("sqlite")
engine = create_engine(address(), pool_pre_ping=True, **({} if SQLITE else {"pool_size": 5, "pool_recycle": 280, "connect_args": {"prepare_threshold": None}}))
if SQLITE:
    @event.listens_for(engine, "connect")
    def _start(conn, _):
        conn.execute("PRAGMA foreign_keys=ON")
        conn.execute("PRAGMA busy_timeout=5000")

meta, Time = MetaData(), DateTime(timezone=True)
briefs = Table("cards_briefs", meta, Column("id", Integer, primary_key=True), Column("owner", String(64), unique=True, nullable=False), Column("client", String(64), unique=True),
               Column("link_no", Integer, nullable=False, default=0), Column("link_until", Time), Column("rev", Integer, nullable=False, default=1), Column("doc", JSON, nullable=False),
               Column("created_at", Time, nullable=False), Column("updated_at", Time, nullable=False, index=True))
versions = Table("cards_versions", meta, Column("id", Integer, primary_key=True), Column("brief", ForeignKey("cards_briefs.id", ondelete="CASCADE"), nullable=False, index=True),
                 Column("number", Integer, nullable=False), Column("title", String(120), nullable=False), Column("lines", JSON, nullable=False), Column("agreed_at", Time, nullable=False))


class Gone(Exception):
    pass


def now():
    return datetime.now(timezone.utc)


def aware(t):
    return t.replace(tzinfo=timezone.utc) if t and t.tzinfo is None else t


def hashed(key):
    return hashlib.sha256(key.encode()).hexdigest()


def client_key(owner_key, number):
    return hmac.new(owner_key.encode(), b"client link %d" % number, hashlib.sha256).hexdigest()[:40]


def setup():
    meta.create_all(engine)


def alive():
    with engine.connect() as c:
        c.execute(text("select 1"))


def create(doc):
    key, t = secrets.token_urlsafe(24), now()
    with engine.begin() as c:
        c.execute(delete(briefs).where(briefs.c.updated_at < t - timedelta(days=KEEP_DAYS)))
        c.execute(insert(briefs).values(owner=hashed(key), doc=doc, rev=1, link_no=0, created_at=t, updated_at=t))
    return key


def _row(c, key, who):
    row = c.execute(select(briefs).where(briefs.c[who] == hashed(key))).mappings().first() if 20 <= len(key or "") <= 80 else None
    if not row or (who == "client" and (not row["link_until"] or aware(row["link_until"]) < now())):
        raise Gone
    return dict(row)


def load(key, who="owner"):
    with engine.connect() as c:
        return _row(c, key, who)


def saved(brief_id):
    with engine.connect() as c:
        rows = c.execute(select(versions).where(versions.c.brief == brief_id).order_by(versions.c.number.desc())).mappings()
        return [{"number": r["number"], "title": r["title"], "lines": r["lines"], "agreed_at": aware(r["agreed_at"]).isoformat()} for r in rows]


def change(key, who, work, **columns):
    """Load, change, save. If someone else saved in between, do it again on the newer copy, so no answer is lost.
    `work(doc)` may return lines to keep as a new agreed version."""
    for _ in range(12):
        with engine.begin() as c:
            row = _row(c, key, who)
            version = work(row["doc"])
            values = {k: v(row) if callable(v) else v for k, v in columns.items()}
            done = c.execute(update(briefs).where(briefs.c.id == row["id"], briefs.c.rev == row["rev"]).values(doc=row["doc"], rev=row["rev"] + 1, updated_at=now(), **values)).rowcount
            if done:
                if version:
                    last = c.execute(select(versions.c.number).where(versions.c.brief == row["id"]).order_by(versions.c.number.desc()).limit(1)).scalar() or 0
                    c.execute(insert(versions).values(brief=row["id"], number=last + 1, title=row["doc"]["title"][:120], lines=version, agreed_at=now()))
                return
    raise RuntimeError("The brief is too busy")


def remove(key):
    with engine.begin() as c:
        c.execute(delete(briefs).where(briefs.c.id == _row(c, key, "owner")["id"]))
