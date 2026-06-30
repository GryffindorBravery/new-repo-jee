"""JEE Intelligent Counselling Pipeline — FastAPI app entrypoint."""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app import __version__
from app.api.routes import health, meta, predict, questionnaire, upload
from app.config import settings
from app.core.data_loader import get_bundle


logging.basicConfig(
    level=settings.log_level,
    format="%(asctime)s %(levelname)-7s %(name)s :: %(message)s",
)
logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Preload data bundle on startup so first request is fast."""
    logger.info("JEE Pipeline v%s starting up…", __version__)
    bundle = get_bundle()
    logger.info(
        "Loaded %d cutoff rows, %d NIRF institutes, %d branch scores",
        len(bundle.cutoffs),
        len(bundle.nirf),
        len(bundle.branch_interest),
    )
    yield
    logger.info("JEE Pipeline shutting down.")


app = FastAPI(
    title="JEE Intelligent Counselling Pipeline",
    description=(
        "Open-source recommendation engine for JEE aspirants. "
        "Suggests institutes and branches based on JEE Advanced + Mains ranks, "
        "gender, home state, and personal interests."
    ),
    version=__version__,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


app.include_router(health.router, tags=["health"])
app.include_router(meta.router, prefix="/meta", tags=["meta"])
app.include_router(questionnaire.router, prefix="/api", tags=["questionnaire"])
app.include_router(upload.router, prefix="/api", tags=["upload"])
app.include_router(predict.router, tags=["predict"])

# ── Serve the HTML+CSS+JS frontend ────────────────────────────────────────
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"

if _FRONTEND_DIR.exists():
    app.mount("/static", StaticFiles(directory=str(_FRONTEND_DIR)), name="static")


@app.get("/", include_in_schema=False)
def root():
    """Serve the HTML frontend. Falls back to JSON if index.html is missing."""
    index = _FRONTEND_DIR / "index.html"
    if index.exists():
        return FileResponse(str(index), media_type="text/html")
    return {
        "message": "JEE Intelligent Counselling Pipeline — API server",
        "api_docs": "http://localhost:8000/docs",
        "health": "http://localhost:8000/health",
        "status": "http://localhost:8000/api/status",
        "note": "Frontend index.html not found in the frontend/ directory.",
    }


@app.get("/api", tags=["root"])
def api_info():
    """JSON catalog of all endpoints — for API consumers."""
    return {
        "name": "JEE Intelligent Counselling Pipeline",
        "version": __version__,
        "frontend_url": "http://localhost:8000/",
        "documentation": "GET /docs",
        "endpoints": {
            "health": "/health",
            "status": "/api/status",
            "predict": "POST /predict",
            "questionnaire_start": "POST /api/questionnaire/start",
            "questionnaire_answer": "POST /api/questionnaire/answer",
            "questionnaire_submit": "POST /api/questionnaire/submit",
            "upload_cutoffs": "POST /api/upload/cutoffs",
            "meta_institutes": "GET /meta/institutes",
            "meta_programs": "GET /meta/programs",
            "meta_states": "GET /meta/states",
        },
    }
