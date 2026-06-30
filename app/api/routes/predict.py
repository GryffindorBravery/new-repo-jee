"""POST /predict — Main recommendation endpoint.

Multi-agent pipeline (deterministic first, LLM last):
  1. Data Agent   — quota routing, gender filter, band classification
  2. Scoring Agent — interest/trend/quality composite scoring
  3. Search Agent  — optional web enrichment for top candidates (if ENABLE_WEB_SEARCH=true)
  4. LLM Agent    — explanations using scores + search context (if ENABLE_LLM=true)

Section A (eligibility) and Section B (recommendations) are always kept separate.
"""
from __future__ import annotations

import logging
from collections import defaultdict

from fastapi import APIRouter

from app.api.schemas import PredictRequest, PredictResponse, SectionARow
from app.core.data_loader import get_bundle
from app.core.gender_filter import filter_by_gender
from app.core.institute_classifier import classify
from app.core.quota_router import compute_filter
from app.core.rank_filter import classify_band
from app.output.section_a import build_section_a_row, should_include_in_section_a
from app.output.section_b import build_supernumerary_entries
from app.output.sorters import sort_section_a
from app.agents.orchestrator import run_recommendation_pipeline
from app.config import settings

router = APIRouter()
logger = logging.getLogger(__name__)


@router.post("/predict", response_model=PredictResponse)
def predict(req: PredictRequest) -> PredictResponse:
    """Run the JEE eligibility + recommendation pipeline.

    Returns:
      - section_a: All eligible (institute, program) rows sorted by prestige, then band.
      - section_b: Interest-aligned recommendations (scored + LLM-explained + web-enriched).
      - explanations: Per-recommendation XAI text, cross-comparison, and overall guidance.
    """
    bundle = get_bundle()
    warnings: list[str] = []

    if req.jee_adv_rank is None:
        warnings.append(
            "JEE Advanced rank not provided — IIT options are excluded from results."
        )

    # ── Stage 1: Data Agent — quota/gender/band filtering ─────────────────
    by_inst_prog: dict[tuple[str, str], list] = defaultdict(list)
    for row in bundle.cutoffs:
        by_inst_prog[(row.institute, row.program)].append(row)

    candidates: list[SectionARow] = []
    for (institute, program), rows in by_inst_prog.items():
        inst_type = classify(institute)
        quota_filter = compute_filter(institute, req.gender, req.home_state)
        applicable = [r for r in rows if quota_filter.matches(r)]
        if not applicable:
            continue

        if inst_type == "IIT":
            if req.jee_adv_rank is None:
                continue
            rank_to_use = req.jee_adv_rank
        else:
            rank_to_use = req.jee_mains_rank

        applicable = filter_by_gender(applicable, req.gender)

        for r in applicable:
            band_result = classify_band(
                rank_to_use,
                r.opening_rank,
                r.closing_rank,
                tolerance_buffer=req.tolerance_buffer,
                reach_buffer=req.reach_buffer,
            )
            if not should_include_in_section_a(band_result, req.include_suppressed):
                continue
            candidates.append(build_section_a_row(r, band_result, rank_to_use))

    # ── Section A: sort + slice ────────────────────────────────────────────
    sorted_candidates = sort_section_a(candidates)
    section_a = sorted_candidates[: req.limit]

    # ── Section B: orchestrated pipeline ─────────────────────────────────
    section_b: list[dict] = []
    explanations: dict | None = None

    # Normalize interests
    interests_to_use: list[str] | dict = (
        req.interests if isinstance(req.interests, (list, dict)) else []
    )

    if interests_to_use:
        student_profile = {
            "jee_adv_rank": req.jee_adv_rank,
            "jee_mains_rank": req.jee_mains_rank,
            "gender": req.gender,
            "home_state": req.home_state,
            "interests": req.interests,
        }
        try:
            result = run_recommendation_pipeline(
                candidates=candidates,
                interests=interests_to_use,
                home_state=req.home_state,
                student_profile=student_profile,
            )
            section_b.extend(result.interest_matches)
            explanations = result.explanations if result.explanations else None

            # Attach explanations to each match entry
            if explanations and explanations.get("recommendation_explanations"):
                recs = explanations["recommendation_explanations"]
                for entry in result.interest_matches:
                    rank_key = str(entry.get("rank", ""))
                    if recs.get(rank_key):
                        entry["explanation"] = recs[rank_key]

            logger.info(
                "Pipeline completed: %d sec-B matches | agents=%s | search_enriched=%d",
                len(result.interest_matches),
                result.agents_used,
                len(result.search_context),
            )
        except Exception as exc:
            logger.error("Recommendation pipeline failed: %s", exc, exc_info=True)

    # Supernumerary opportunities (female students only)
    if req.gender == "Female":
        section_b.extend(
            build_supernumerary_entries(candidates, req.home_state, n=settings.section_b_supernumerary_n)
        )

    return PredictResponse(
        status="success",
        input_summary={
            "jee_adv_rank": req.jee_adv_rank,
            "jee_mains_rank": req.jee_mains_rank,
            "gender": req.gender,
            "home_state": req.home_state,
            "interests": req.interests,
        },
        section_a=section_a,
        section_b=section_b,
        warnings=warnings,
        meta={
            "total_eligible_rows": len(candidates),
            "returned_rows": len(section_a),
            "data_version": "JEE_2025_Cutoffs.xlsx (OPEN category only)",
            "limit": req.limit,
            "llm_source": (explanations or {}).get("_source", "none"),
            "search_enabled": settings.enable_web_search,
        },
        explanations=explanations,
    )
