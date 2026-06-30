"""Recommendation Orchestrator — coordinates the multi-agent pipeline.

Pipeline stages (in order):
  1. Score  — deterministic composite scoring (no LLM, no web)
  2. Search — optional web enrichment for top-N candidates (SearchAgent)
  3. LLM    — explanations using scores + search context (GroqClient)

The LLM is always the LAST stage. Stages 1 and 2 run deterministically so
that the LLM has structured, factual data — reducing hallucination risk.

ENV controls:
  ENABLE_LLM=true              enable Groq explanations
  ENABLE_WEB_SEARCH=true       enrich candidates with live search data
  VERIFY_DATA_WITH_SEARCH=false cross-check cutoffs (slower)
"""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.agents.search_agent import get_search_agent
from app.intelligence.interest_mapper import top_interest_recommendations, score_eligible_rows
from app.llm.groq_client import generate_explanations
from app.output.section_b import normalize_interest_keys

logger = logging.getLogger(__name__)


@dataclass
class OrchestratorResult:
    """Final output from the orchestration pipeline."""
    interest_matches: list[dict]
    explanations: dict
    search_context: dict[str, dict]   # key = "{institute}::{program}"
    timing: dict[str, float]
    agents_used: list[str]


def run_recommendation_pipeline(
    *,
    candidates: list[Any],          # SectionARow list
    interests: list[str] | dict,
    home_state: str | None,
    student_profile: dict,
    n: int | None = None,
) -> OrchestratorResult:
    """Run the full recommendation pipeline.

    Args:
        candidates: All eligible Section A rows (SectionARow objects).
        interests:  Interest clusters as list of str or {cluster: weight} dict.
        home_state: Student's home state for geo scoring.
        student_profile: {jee_mains_rank, jee_adv_rank, gender, home_state, interests}
        n:           Max Section B candidates to return (defaults to settings.section_b_interest_n).

    Returns:
        OrchestratorResult with interest_matches, explanations, timing.
    """
    t0 = time.monotonic()
    timing: dict[str, float] = {}
    agents_used: list[str] = []

    target_n = n or settings.section_b_interest_n

    # ─── Stage 1: Deterministic scoring ───────────────────────────────────
    normalized = normalize_interest_keys(interests) if isinstance(interests, list) else interests

    candidate_dicts = [
        {
            "institute": c.institute,
            "program": c.program,
            "program_canonical": c.program_canonical,
            "quota": c.quota,
            "gender": c.gender,
            "institute_tier": c.institute_tier,
            "branch_tier": c.branch_tier,
            "admission_probability": c.admission_probability,
        }
        for c in candidates
    ]

    top_scores = top_interest_recommendations(
        candidate_dicts, normalized, home_state=home_state, n=target_n
    )
    timing["scoring"] = time.monotonic() - t0
    agents_used.append("scoring_agent")

    interest_matches = [
        {"type": "interest_match", "rank": i, **br.to_dict()}
        for i, br in enumerate(top_scores, 1)
    ]

    # ─── Stage 2: Web Search Enrichment ──────────────────────────────────
    t1 = time.monotonic()
    search_context: dict[str, dict] = {}

    if settings.enable_web_search and interest_matches:
        try:
            agent = get_search_agent()
            search_context = agent.enrich_top_candidates(
                interest_matches, n=settings.web_search_enrich_top_n
            )
            agents_used.append("search_agent")
            logger.info(
                "SearchAgent enriched %d/%d candidates",
                len(search_context), len(interest_matches),
            )
        except Exception as exc:
            logger.warning("SearchAgent failed: %s — continuing without search data", exc)
    timing["search"] = time.monotonic() - t1

    # ─── Stage 3: LLM Explanations ───────────────────────────────────────
    t2 = time.monotonic()
    explanations: dict = {}

    if settings.enable_llm and interest_matches:
        try:
            # Build enriched profile (includes search context for richer prompts)
            enriched_profile = {
                **student_profile,
                "_search_available": bool(search_context),
            }
            # Attach search context to each match so groq_client can build richer prompts
            enriched_matches = []
            for m in interest_matches:
                ctx_key = f"{m['institute']}::{m.get('program_canonical') or m['program']}"
                enriched_matches.append({**m, "_search": search_context.get(ctx_key, {})})

            explanations = generate_explanations(enriched_profile, enriched_matches)

            # Attach per-card explanation text
            recs = explanations.get("recommendation_explanations", {})
            for entry in interest_matches:
                rank_key = str(entry.get("rank", ""))
                if recs.get(rank_key):
                    entry["explanation"] = recs[rank_key]

            agents_used.append("llm_agent")
        except Exception as exc:
            logger.warning("LLM agent failed: %s", exc)

    timing["llm"] = time.monotonic() - t2
    timing["total"] = time.monotonic() - t0

    return OrchestratorResult(
        interest_matches=interest_matches,
        explanations=explanations,
        search_context=search_context,
        timing=timing,
        agents_used=agents_used,
    )
