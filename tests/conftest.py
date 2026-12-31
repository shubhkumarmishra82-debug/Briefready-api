import os
import sys
import tempfile
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", f"sqlite:///{tempfile.mkdtemp()}/test.db")
for name in ("PROXY_KEY", "GEMINI_API_KEY"):
    os.environ.pop(name, None)

COACHING = "I need a simple website for my coaching classes. Students should be able to see notes and pay fees online. Please make it fast."


@pytest.fixture
def web():
    from fastapi.testclient import TestClient

    from app import main, store  # accounts are loaded by main
    main._calls.clear()
    with TestClient(main.app) as c:
        yield c
    with store.engine.begin() as c:
        for t in reversed(store.meta.sorted_tables):
            c.execute(t.delete())
