"""FastAPI application: JSON API plus the built React frontend (web/dist) when present.

Run:  uvicorn quant90.api.app:create_app --factory --host 127.0.0.1 --port 8000
"""
from __future__ import annotations

import os
import sys
import threading
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from quant90.api import deps, security
from quant90.api.routes_admin import router as admin_router
from quant90.api.routes_auth import router as auth_router
from quant90.api.routes_billing import router as billing_router
from quant90.api.routes_member import router as member_router
from quant90.api.settings import seed_plans

DIST = Path(__file__).resolve().parents[3] / "web" / "dist"
CSP = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "connect-src 'self'; font-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def _warm() -> None:
    """Build the football rating table once in the background so the first forecast request is not slow."""
    try:
        from quant90.services import center
        with deps.factory()() as s:
            center._football_frame(s)
    except Exception:  # noqa: BLE001 - warm-up is best effort; requests recompute on demand
        pass


def create_app() -> FastAPI:
    security._secret()  # fail at start-up, not on first login, if production is misconfigured
    app = FastAPI(title="QUANT90 API", version="1.0.0", docs_url=None if security.is_production() else "/api/docs",
                  redoc_url=None, openapi_url=None if security.is_production() else "/api/openapi.json")
    with deps.factory()() as s:
        seed_plans(s)
        s.commit()

    if os.environ.get("QUANT90_NO_WARM") != "1" and "pytest" not in sys.modules:
        threading.Thread(target=_warm, daemon=True, name="forecast-warmup").start()

    @app.middleware("http")
    async def headers(request: Request, call_next):
        resp = await call_next(request)
        resp.headers.update({"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                             "Referrer-Policy": "strict-origin-when-cross-origin",
                             "Permissions-Policy": "geolocation=(), camera=(), microphone=()",
                             "Content-Security-Policy": CSP})
        if request.url.path.startswith("/api/"):
            resp.headers["Cache-Control"] = "no-store"
        if security.is_production():
            resp.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
        return resp

    for r in (auth_router, member_router, billing_router, admin_router):
        app.include_router(r)

    @app.get("/api/health")
    def health():
        return {"ok": True}

    if DIST.exists():
        app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "not found"}, status_code=404)
            f = (DIST / path).resolve()
            if path and f.is_file() and DIST.resolve() in f.parents:
                return FileResponse(f)
            return FileResponse(DIST / "index.html")
    return app

