"""Health and status endpoints."""
from __future__ import annotations

from fastapi import APIRouter

from app.api.schemas import HealthResponse
from app.config import settings
from app.core.data_loader import get_bundle
from app.llm.groq_client import check_llm_status

router = APIRouter()


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Health check — verifies data bundle loaded successfully."""
    bundle = get_bundle()
    return HealthResponse(
        status="ok",
        data_loaded=len(bundle.cutoffs) > 0,
        cutoff_rows=len(bundle.cutoffs),
        nirf_institutes=len(bundle.nirf),
    )


@router.get("/api/status")
def status() -> dict:
    """Detailed system status — agents, LLM, web search, data.

    Useful for debugging configuration issues.
    """
    bundle = get_bundle()
    llm = check_llm_status()
    return {
        "version": "2.0.0",
        "data": {
            "cutoff_rows": len(bundle.cutoffs),
            "nirf_institutes": len(bundle.nirf),
            "branch_interest_programs": len(bundle.branch_interest),
            "trend_signals": len(bundle.trend_signals),
        },
        "agents": {
            "scoring_agent": "always_on",
            "search_agent": {
                "enabled": settings.enable_web_search,
                "max_results_per_query": settings.web_search_max_results,
                "enrich_top_n": settings.web_search_enrich_top_n,
                "verify_data": settings.verify_data_with_search,
            },
            "llm_agent": llm,
        },
        "section_b": {
            "interest_candidates": settings.section_b_interest_n,
            "supernumerary_candidates": settings.section_b_supernumerary_n,
        },
    }
