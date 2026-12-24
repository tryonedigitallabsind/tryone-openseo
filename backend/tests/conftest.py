import os
import socket
import sys
import tempfile
import threading
import time
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / "backend"), str(ROOT / "testsite")]


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


SITE_PORT, OTHER_PORT = _free_port(), _free_port()
TMP = tempfile.mkdtemp(prefix="openseo-test-")
# Settings are read once, at import, so the environment is prepared first.
os.environ.update(
    OPENSEO_DATABASE_URL=os.environ.get("TEST_DATABASE_URL", f"sqlite:///{TMP}/test.db"),
    OPENSEO_ALLOW_PRIVATE_TARGETS=f"127.0.0.1:{SITE_PORT},127.0.0.1:{OTHER_PORT}",
    OPENSEO_MIN_DELAY_MS="0",
    OPENSEO_RATE_LIMIT_PER_MINUTE="1000",
    OPENSEO_FRONTEND_DIST=f"{TMP}/no-frontend",
    OPENSEO_API_TOKEN="",
)

from server import serve  # noqa: E402


@pytest.fixture(scope="session")
def site():
    external = f"http://127.0.0.1:{OTHER_PORT}"
    servers = [serve(SITE_PORT, external), serve(OTHER_PORT, external)]
    for s in servers:
        threading.Thread(target=s.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{SITE_PORT}"
    for s in servers:
        s.shutdown()
        s.server_close()


@pytest.fixture(scope="session")
def client():
    from fastapi.testclient import TestClient

    from app.main import app

    with TestClient(app) as test_client:
        yield test_client


FAST = {"delay_ms": 0, "concurrency": 4, "max_pages": 100, "max_depth": 5, "timeout": 5}


def wait_for(client, crawl_id: int, timeout: float = 40) -> dict:
    end = time.time() + timeout
    while time.time() < end:
        crawl = client.get(f"/api/crawls/{crawl_id}").json()
        if crawl["status"] not in ("queued", "running"):
            return crawl
        time.sleep(0.1)
    raise AssertionError("crawl did not finish in time")


@pytest.fixture(scope="session")
def audit(client, site):
    """One full crawl of the test website, shared by the API tests."""
    project = client.post("/api/projects", json={"name": "Sample site", "url": site + "/", "config": FAST}).json()
    started = client.post(f"/api/projects/{project['id']}/crawl", json=FAST)
    assert started.status_code == 202, started.text
    crawl = wait_for(client, started.json()["id"])
    assert crawl["status"] == "completed", crawl
    return {"project": project, "crawl": crawl}
