"""Application entry point: python -m uvicorn epiload.main:app"""
import asyncio, logging
from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from . import config, scheduler, staffing, ed_flow, ed_encounters
from .db import transaction
from .migrate import upgrade
from .seed import seed, ensure_ops_accounts, link_demo_operations
from .frozen_models import verify_artifacts
from .routes import api
from .routes_staff import api as staff_api
from .routes_care import api as care_api
from .routes_transfer import api as transfer_api
from .routes_clinical import api as clinical_api

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("epiload")


@asynccontextmanager
async def lifespan(app: FastAPI):
    config.validate_hosted_demo()
    art = verify_artifacts()
    if not art["ok"]:
        raise RuntimeError(f"Frozen model artifacts changed: {art['mismatched']}")
    upgrade()
    creds = seed()
    ensure_ops_accounts()
    link_demo_operations()
    staffing.backfill_identities()
    with transaction() as s:
        ed_flow.ensure_history(s)
        ed_encounters.backfill(s)
    if creds:
        log.warning("First run: initial credentials written to %s", creds)
    task = None
    if config.SCHEDULER_ENABLED:
        await asyncio.to_thread(scheduler.tick)  # forecasts ready before the first page load
        task = asyncio.create_task(scheduler.run_forever())
    yield
    if task:
        task.cancel()


app = FastAPI(title="EpiLoad Platform", version=config.VERSION, lifespan=lifespan,
              description="Regional hospital capacity coordination. Synthetic operations; not for clinical use.",
              docs_url=None if config.HOSTED_DEMO else "/docs", redoc_url=None if config.HOSTED_DEMO else "/redoc",
              openapi_url=None if config.HOSTED_DEMO else "/openapi.json")
app.include_router(api)
app.include_router(clinical_api)
app.include_router(staff_api)
app.include_router(care_api)
app.include_router(transfer_api)


@app.middleware("http")
async def security_headers(request: Request, call_next):
    resp = await call_next(request)
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "DENY"
    resp.headers["Referrer-Policy"] = "no-referrer"
    resp.headers["Permissions-Policy"] = "geolocation=(), camera=(), microphone=()"
    if not request.url.path.startswith(("/docs", "/redoc", "/openapi.json")):
        resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                                   "script-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'")
    if config.SECURE_COOKIES_HTTPS:
        resp.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    if request.url.path.startswith("/api/"):
        resp.headers["Cache-Control"] = "no-store"
    return resp


@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    log.exception("Unhandled error on %s %s", request.method, request.url.path)
    return JSONResponse({"detail": "Internal error. The action was not completed; please retry."}, status_code=500)


dist = config.FRONTEND_DIST
if (dist / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found"}, status_code=404)
        f = dist / path
        return FileResponse(f if path and f.is_file() and dist in f.resolve().parents else dist / "index.html")
else:
    @app.get("/", include_in_schema=False)
    def no_frontend():
        return JSONResponse({"detail": "Frontend not built. Run: cd frontend && npm install && npm run build"})
