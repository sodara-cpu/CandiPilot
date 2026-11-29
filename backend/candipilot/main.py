"""Application web CandiPilot v2 (API). Lancement : uvicorn candipilot.main:app"""
from __future__ import annotations

import io
import logging
import zipfile
from functools import lru_cache
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from . import db
from .config import get_settings
from .routers import account, agent, work

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
app = FastAPI(title="CandiPilot", version="2.0.0", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(account.router)
app.include_router(work.router)
app.include_router(agent.router)
app.include_router(agent.hooks)


@app.middleware("http")
async def cache_policy(request, call_next):
    """Page et scripts revalidés à chaque visite (ETag) : un déploiement est visible sans vider le cache.
    Les polices, qui ne changent pas, restent en cache longtemps."""
    response = await call_next(request)
    path = request.url.path
    if not path.startswith("/api") and "cache-control" not in response.headers:
        immutable = path.endswith(".woff2")
        response.headers["Cache-Control"] = "public, max-age=31536000, immutable" if immutable else "no-cache"
    return response


@app.get("/healthz", include_in_schema=False)
def healthz():
    """Ne touche pas la base (le ping de réveil ne doit pas réveiller Neon)."""
    return {"ok": True, "brain": "simulé" if get_settings().use_fake_llm else "claude"}


@app.get("/readyz", include_in_schema=False)
def readyz():
    with db.engine.connect() as c:
        c.execute(text("select 1"))
    return {"ok": True}


@app.exception_handler(ValueError)
def value_error(_, exc: ValueError):
    return JSONResponse({"detail": str(exc)}, status_code=422)


ROOT = Path(__file__).resolve().parent.parent.parent
EXTENSION = ROOT / "extension"


@lru_cache(maxsize=1)
def _extension_zip() -> bytes:
    """Archive de l'extension Chrome, construite une fois par processus. Un seul dossier racine :
    après décompression, c'est lui qu'on choisit dans « Charger l'extension non empaquetée »."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(EXTENSION.rglob("*")):
            if f.is_file() and not f.name.startswith("."):
                z.write(f, f"candipilot-extension/{f.relative_to(EXTENSION).as_posix()}")
    return buf.getvalue()


@app.get("/extension.zip", include_in_schema=False)
def extension_zip():
    if not (EXTENSION / "manifest.json").is_file():
        return JSONResponse({"detail": "Extension indisponible sur cette instance."}, status_code=404)
    return Response(_extension_zip(), media_type="application/zip",
                    headers={"Content-Disposition": 'attachment; filename="candipilot-extension.zip"'})


INSTALL = Path(__file__).parent / "install"


@app.get("/install/{name}", include_in_schema=False)
def installer(name: str):
    """Scripts d'installation avec mise à jour automatique de l'extension (Mac, Windows)."""
    if name not in ("mac.sh", "windows.ps1"):
        return JSONResponse({"detail": "Introuvable."}, status_code=404)
    base = get_settings().public_url.rstrip("/")
    text = (INSTALL / name).read_text(encoding="utf-8").replace("__BASE__", base)
    return Response(text, media_type="text/plain; charset=utf-8")


WEB = ROOT / "web"
if (WEB / "index.html").is_file():
    if (WEB / "assets").is_dir():
        app.mount("/assets", StaticFiles(directory=WEB / "assets"), name="assets")

    @app.get("/", include_in_schema=False)
    def index():
        return FileResponse(WEB / "index.html")
