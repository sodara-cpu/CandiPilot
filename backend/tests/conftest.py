"""Environnement de test : base SQLite neuve migrée par Alembic, cerveau simulé, aucun réseau."""
import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp()
os.environ.update(DATABASE_URL=os.environ.get("CANDIPILOT_TEST_DATABASE_URL") or f"sqlite:///{_TMP}/test.db", CANDIPILOT_FAKE_LLM="1", CANDIPILOT_CATALOG_SOURCES="0",
                  CANDIPILOT_N8N_WEBHOOK_URL="https://n8n.example.test/webhook/candipilot", CANDIPILOT_HOOKS_SECRET="s3cret")
os.environ.pop("ANTHROPIC_API_KEY", None)
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402
import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

cfg = Config(str(ROOT / "alembic.ini"))
cfg.set_main_option("script_location", str(ROOT / "alembic"))
cfg.attributes["configure_logger"] = False
command.upgrade(cfg, "head")

from fastapi.testclient import TestClient  # noqa: E402

from candipilot.main import app  # noqa: E402
from candipilot.services import notify  # noqa: E402
from conftest_helpers import cv_pdf  # noqa: E402,F401


@pytest.fixture
def sent(monkeypatch):
    """Notifications envoyées au webhook n8n (interceptées)."""
    calls = []

    def fake_post(url, **kw):
        calls.append({"url": url, **kw})
        return True
    monkeypatch.setattr(notify, "_post", fake_post)
    return calls


@pytest.fixture
def client():
    from candipilot.security import login_limiter, reset_limiter
    login_limiter.hits.clear()   # chaque test part d'un compteur anti-force brute vierge
    reset_limiter.hits.clear()
    with TestClient(app) as c:
        c.headers["X-CandiPilot"] = "1"
        yield c


GREENHOUSE = {"jobs": [
    {"absolute_url": "https://boards.greenhouse.io/acme/jobs/1", "title": "Analyste financier", "location": {"name": "Paris"},
     "content": "<p>Analyste financier, modélisation, Excel</p>", "id": 1, "updated_at": "2026-11-20"},
    {"absolute_url": "https://boards.greenhouse.io/acme/jobs/2", "title": "Chef de cuisine", "location": {"name": "Paris"},
     "content": "<p>Cuisine</p>", "id": 2, "updated_at": "2026-11-20"},
]}


@pytest.fixture
def fake_sources(monkeypatch):
    from candipilot.services import discovery

    def handler(req: httpx.Request):
        if "greenhouse" in req.url.host:
            last = req.url.path.rstrip("/").split("/")[-1]
            if last.isdigit():  # détail d'une offre
                job = next((j for j in GREENHOUSE["jobs"] if str(j["id"]) == last), None)
                return httpx.Response(200, json=job) if job else httpx.Response(404)
            return httpx.Response(200, json={"jobs": [{k: v for k, v in j.items() if k != "content"} for j in GREENHOUSE["jobs"]]})
        return httpx.Response(404)
    monkeypatch.setattr(discovery, "http", lambda: httpx.Client(transport=httpx.MockTransport(handler)))
    return [{"platform": "greenhouse", "token": "acme", "company": "Acme"}]
