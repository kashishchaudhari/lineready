import os
import sys
import uuid
from pathlib import Path

os.environ["CLICKHOUSE_DB"] = f"lr_test_{uuid.uuid4().hex[:8]}"  # each test process gets its own database
os.environ.pop("ANTHROPIC_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pytest  # noqa: E402

from lineready.config import sites  # noqa: E402
from lineready.store import Store  # noqa: E402


@pytest.fixture(params=["oak", "river"])
def site(request):
    return sites()[request.param]


@pytest.fixture(scope="session")
def oak():
    return sites()["oak"]


@pytest.fixture(scope="session")
def db():
    s = Store()
    try:
        s.setup()
    except Exception as e:
        if os.environ.get("CI") or os.environ.get("NEED_DB"):
            raise
        pytest.skip(f"no database here: {e}")
    yield s
    s.ch.command(f"DROP DATABASE `{s.db}`")
