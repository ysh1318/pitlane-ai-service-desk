import json
import random
import sys
from pathlib import Path

import httpx
import pytest

ROOT = Path(__file__).resolve().parents[2]
for p in (ROOT / "agent", ROOT / "mock-tools", ROOT / "eval"):
    sys.path.insert(0, str(p))

DEV = ROOT / "dev"


def load_dev(kind: str = "labelled"):
    """Yield (thread, label_or_None) for every dev thread."""
    for f in sorted((DEV / kind / "threads").glob("*.json")):
        thread = json.loads(f.read_text(encoding="utf-8"))
        lab_file = DEV / kind / "labels" / f.name
        label = json.loads(lab_file.read_text(encoding="utf-8")) if lab_file.exists() else None
        yield thread, label


@pytest.fixture
def mock_tools(monkeypatch):
    """The real mock-tools app, served in-process, with the real 15% failure rate."""
    import app as mock  # mock-tools/app.py

    mock.cfg.failure_rate = 0.15
    mock.cfg.min_delay_ms = 0
    mock.cfg.max_delay_ms = 0
    mock.cfg.rng = random.Random(20270112)
    mock.load_state()

    transport = httpx.ASGITransport(app=mock.app)
    real_client = httpx.AsyncClient
    monkeypatch.setattr(httpx, "AsyncClient", lambda **kw: real_client(transport=transport, base_url="http://mock", **kw))
    monkeypatch.setenv("MOCK_TOOLS_URL", "http://mock")
    # keep retry backoff from dominating the test run
    import tools_client
    real_sleep = tools_client.asyncio.sleep
    monkeypatch.setattr(tools_client.asyncio, "sleep", lambda s: real_sleep(min(s, 0.02)))
    return mock
