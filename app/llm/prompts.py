"""Prompt builders for the Groq LLM integration.

Single batched call per request:
  - system prompt defines the counsellor persona and output schema
  - user prompt includes student profile + top recommendations + (optional) search data
  - response is a single JSON object with all explanations
"""
from __future__ import annotations

import json
from typing import Any


SYSTEM_PROMPT = """You are an expert JEE counsellor with 15+ years of experience guiding
Indian engineering aspirants through JoSAA counselling.

Your output MUST be valid JSON with this EXACT schema — no extra keys, no markdown:
{
  "recommendation_explanations": {
    "1": "<120-word explanation for recommendation #1>",
    "2": "<120-word explanation for recommendation #2>",
    ...
  },
  "cross_comparison": "<200-word paragraph comparing the top 3 options — trade-offs of institute brand vs branch fit vs admission safety>",
  "overall_guidance": "<150-word strategic paragraph covering: what rank range to target, JoSAA choice-list strategy, preparation tips>"
}

RULES:
  - Cite SPECIFIC numbers (rank, percentage, LPA, year) where data is provided
  - Reference REAL companies, programs, and career paths when search data is provided
  - Be HONEST about uncertainty — use "historically" / "typically" / "based on 2025 data" qualifiers
  - Tailor EVERY sentence to the student's interests and rank — nothing generic
  - If web-search data is provided in the prompt, USE IT to make explanations data-backed
  - NEVER invent placement statistics, rankings, or cutoffs not in the prompt
  - Return ONLY the JSON — no preamble, no postfix, no markdown code fence
"""


def _format_search_context(search: dict) -> str:
    """Format a candidate's search enrichment data for the prompt."""
    if not search:
        return ""
    lines: list[str] = []

    trend = search.get("trend", {}).get("summary", "")
    placements = search.get("placements", {}).get("summary", "")
    scope = search.get("scope", {}).get("summary", "")
    verify = search.get("verification", {})

    if trend:
        lines.append(f"  Market demand (live search): {trend}")
    if placements:
        lines.append(f"  Placements (live search): {placements}")
    if scope:
        lines.append(f"  Future scope (live search): {scope}")
    if verify.get("verified"):
        lines.append(f"  Cutoff verified via search: YES")

    return "\n".join(lines)


def build_user_prompt(
    student_profile: dict,
    recommendations: list[dict],
) -> str:
    """Build the LLM user prompt from student profile + recommendations.

    Each recommendation may include a '_search' key with enrichment data
    from the SearchAgent — this is injected into the prompt to give the
    LLM real data to work with.
    """
    mains = student_profile.get("jee_mains_rank", "N/A")
    adv = student_profile.get("jee_adv_rank")
    gender = student_profile.get("gender", "N/A")
    state = student_profile.get("home_state", "N/A")

    raw_interests = student_profile.get("interests") or []
    if isinstance(raw_interests, dict):
        interests_str = ", ".join(
            f"{k}({v:.0%})" for k, v in sorted(raw_interests.items(), key=lambda x: -x[1])[:5]
        )
    else:
        interests_str = ", ".join(raw_interests) if raw_interests else "(not specified)"

    has_search = student_profile.get("_search_available", False)

    lines: list[str] = [
        "=== STUDENT PROFILE ===",
        f"JEE Mains Rank   : {mains}",
        f"JEE Advanced Rank: {adv if adv else 'N/A (IITs excluded)'}",
        f"Gender           : {gender}",
        f"Home State       : {state}",
        f"Interests        : {interests_str}",
        f"Live search data : {'YES — use it to cite real facts' if has_search else 'NO — use only provided scores'}",
        "",
        f"=== TOP {len(recommendations)} RECOMMENDATIONS (sorted by composite fit) ===",
    ]

    for i, r in enumerate(recommendations, 1):
        search_ctx = _format_search_context(r.get("_search", {}))
        composite_pct = int(r.get("composite_score", 0) * 100)
        interest_pct = int(r.get("interest_score", 0) * 100)
        trend_pct = int(r.get("trend_score", 0) * 100)
        quality_pct = int(r.get("quality_score", 0) * 100)
        admit_pct = int(r.get("admission_probability", 0) * 100)
        band = r.get("band", "?")

        lines.append(f"\n[{i}] {r.get('institute', '?')}")
        lines.append(f"    Program    : {r.get('program_canonical') or r.get('program', '?')}")
        lines.append(f"    Quota/Pool : {r.get('quota', '?')} | {r.get('gender', '?')}")
        lines.append(
            f"    Scores     : composite={composite_pct}% | interest={interest_pct}% | "
            f"trend={trend_pct}% | quality={quality_pct}%"
        )
        lines.append(f"    Admission  : {admit_pct}% probability ({band} band)")

        if search_ctx:
            lines.append("    === WEB DATA ===")
            lines.append(search_ctx)

    lines.append(
        "\nGenerate the JSON with: recommendation_explanations (one per number), "
        "cross_comparison, and overall_guidance."
    )
    return "\n".join(lines)


# ── Template fallbacks (no LLM) ───────────────────────────────────────────


def build_template_explanation(
    *,
    institute: str,
    program: str,
    interest_score: float,
    trend_score: float,
    quality_score: float,
    composite_score: float,
    band: str,
    admission_prob: float,
    interests: list[str],
) -> str:
    """Deterministic template explanation used when LLM is unavailable."""
    interests_str = ", ".join(interests) if interests else "your stated interests"

    tier_msg = (
        "Top-tier IIT/NIT with excellent placement ecosystem."
        if quality_score >= 0.8
        else "Well-regarded NIT/IIIT with solid industry connections."
        if quality_score >= 0.5
        else "Verify NIRF ranking and recent placements before finalizing."
    )

    trend_msg = (
        f"{program} is seeing explosive demand — very strong hiring market."
        if trend_score >= 0.9
        else f"{program} has steady, growing market demand."
        if trend_score >= 0.7
        else f"Consider verifying current job market for {program}."
    )

    band_msg = {
        "DREAM": "This is comfortably within your reach — strong fit.",
        "SAFE": "Good chance of admission — solid, reliable choice.",
        "MODERATE": "Competitive but achievable — worth including.",
        "REACH": "Aspirational pick — have backup options ready.",
    }.get(band, "")

    return (
        f"Your interest in {interests_str} aligns {int(interest_score*100)}% "
        f"with {program}. {tier_msg} {trend_msg} "
        f"Admission probability: {int(admission_prob*100)}%. {band_msg} "
        f"Composite fit score: {int(composite_score*100)}/100."
    )


def build_template_comparison(recommendations: list[dict]) -> str:
    if not recommendations:
        return "No recommendations to compare."
    lines = ["Comparing your top options:"]
    for i, r in enumerate(recommendations[:3], 1):
        lines.append(
            f"{i}. {r.get('institute')} ({r.get('program_canonical', r.get('program'))}) "
            f"— fit {int(r.get('composite_score', 0)*100)}/100, "
            f"admission {int(r.get('admission_probability', 0)*100)}%"
        )
    if len(recommendations) >= 2:
        a, b = recommendations[0], recommendations[1]
        lines.append(
            f"Prefer option 1 if institute prestige matters; option 2 if branch fit matters more. "
            f"({a.get('program_canonical')} vs {b.get('program_canonical')})"
        )
    return " ".join(lines)


def build_template_overall(student_profile: dict, recs: list[dict]) -> str:
    if not recs:
        return (
            "No recommendations generated. Add interest tags (coding, ai_ml, research…) "
            "to the questionnaire or direct predict form for personalized suggestions."
        )
    mains = student_profile.get("jee_mains_rank", "?")
    adv = student_profile.get("jee_adv_rank")
    if adv:
        return (
            f"With JEE Advanced rank {adv} and Mains {mains}, prioritize IITs in your "
            f"top JoSAA choices — they use Advanced rank for admission. NITs and IIITs "
            f"below are your safety net. The recommendations above are ranked by composite "
            f"fit for your interest profile."
        )
    return (
        f"With JEE Mains rank {mains}, focus on Premier NITs and IIITs — IITs require "
        f"JEE Advanced rank (not provided). Fill your JoSAA list with REACH options first, "
        f"SAFE options in the middle, and DREAM options at the end to maximize your seat."
    )
