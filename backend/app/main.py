import logging
import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse

from app import auth, config, generation, store
from app.config import FRONTEND_ORIGINS
from app.database.migrations import assert_schema_current, check_fts5, schema_revisions
from app.logging_config import RequestContextMiddleware, setup_logging
from app.routes.auth import router as auth_router
from app.routes.chat import router as chat_router
from app.routes.conversations import router as conversations_router
from app.routes.usage import router as usage_router

setup_logging()
log = logging.getLogger("archon")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    errors, warnings = config.validate()
    for warning in warnings:
        log.warning(warning)
    if errors:
        raise RuntimeError("Invalid settings in backend/.env:\n  - " + "\n  - ".join(errors))
    log.info("archon starting", extra=config.public_summary())
    if not config.AUTH_REQUIRED:
        log.warning("AUTH_REQUIRED is false: every endpoint is open. Only use this for local development.")
    check_fts5()
    assert_schema_current()  # refuses to start on an out-of-date database: run 'alembic upgrade head'
    interrupted = store.recover_interrupted()
    if interrupted:
        log.warning("marked %d reply(ies) interrupted by the last restart", interrupted)
    pruned = store.prune_old_events()
    if pruned:
        log.info("pruned %d old event(s)", pruned)
    yield
    await generation.shutdown()


# The API docs list every endpoint, so they are only served while authentication is off (development).
_docs = None if config.AUTH_REQUIRED else "/docs"
app = FastAPI(
    title="Archon API", lifespan=lifespan,
    docs_url=_docs, redoc_url=None, openapi_url=None if config.AUTH_REQUIRED else "/openapi.json",
    dependencies=[Depends(auth.check_origin)],  # applies to every route
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=FRONTEND_ORIGINS,
    allow_credentials=True,  # the dev server on another port must be allowed to send the session cookie
    allow_methods=["*"],
    allow_headers=["*"],
    expose_headers=["X-Request-ID"],  # so the React app can show the id when something fails
)
# Added after CORS, so it is the outermost layer and also sees rejected and preflight requests.
app.add_middleware(RequestContextMiddleware)


@app.exception_handler(store.NotFound)
async def _not_found(_request: Request, exc: store.NotFound):
    return JSONResponse({"detail": str(exc) or "Not found."}, status_code=404)


@app.exception_handler(store.Conflict)
async def _conflict(_request: Request, exc: store.Conflict):
    return JSONResponse({"detail": str(exc)}, status_code=409)


# Everything except /api/health, /api/ready and POST /api/auth/pair needs a paired device.
_signed_in = [Depends(auth.require_device)]
app.include_router(auth_router)  # decides per route (pairing is public)
app.include_router(chat_router, dependencies=_signed_in)  # legacy POST /api/chat, removed in Phase 4.6
app.include_router(conversations_router, dependencies=_signed_in)
app.include_router(usage_router, dependencies=_signed_in)


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/ready")
def ready():
    """Local dependencies only: the database is reachable and migrated to the latest revision."""
    try:
        current, head = schema_revisions()
    except Exception:
        log.exception("readiness check could not read the database")
        return JSONResponse({"status": "not_ready", "reason": "database_unreachable"}, status_code=503)
    ok = current == head
    return JSONResponse({"status": "ready" if ok else "not_ready", "schema": current, "expected": head},
                        status_code=200 if ok else 503)


# ---- the React app (Phase 4.6) -----------------------------------------------------
# Registered last, so it only answers what no API route claimed. The files are public on purpose: they are
# only the interface. Every call the interface makes still needs a paired device.
_dist_root = os.path.realpath(config.FRONTEND_DIST)
_index_file = os.path.join(_dist_root, "index.html")
if os.path.isfile(_index_file):
    log.info("serving the React app from %s", _dist_root)

    @app.get("/{path:path}", include_in_schema=False)
    def serve_app(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found.")
        candidate = os.path.realpath(os.path.join(_dist_root, path))
        if path and candidate.startswith(_dist_root + os.sep) and os.path.isfile(candidate):
            long_lived = path.startswith("assets/")  # build output has a hash in its name
            return FileResponse(candidate, headers={
                "Cache-Control": "public, max-age=31536000, immutable" if long_lived else "no-cache"})
        if path.startswith("assets/"):
            raise HTTPException(status_code=404, detail="Not found.")
        return FileResponse(_index_file, headers={"Cache-Control": "no-cache"})  # the app handles its own screens
