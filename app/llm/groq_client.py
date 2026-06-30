"""Groq API wrapper — rate-limit aware, cached, with graceful template fallback.

A single batched call per request generates explanations for ALL top recommendations.
On API failure, rate-limit hit, or missing key: returns template-based explanations
so every response always contains useful content.
"""
from __future__ import annotations

import json
import logging
from typing import Any

from app.config import settings
from app.llm.cache import get_cache
from app.llm.model_router import estimate_tokens, select_model
from app.llm.prompts import (
    SYSTEM_PROMPT,
    build_template_comparison,
    build_template_explanation,
    build_template_overall,
    build_user_prompt,
)
from app.llm.rate_limiter import get_rate_limiter

logger = logging.getLogger(__name__)


def _try_parse_json(text: str) -> dict | None:
    """Extract JSON from LLM response (handles markdown code fences)."""
    text = text.strip()
    # Strip ```json / ``` fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        text = "\n".join(lines[1:])
        if text.endswith("```"):
            text = text[:-3].strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end != -1:
            try:
                return json.loads(text[start : end + 1])
            except json.JSONDecodeError:
                pass
    return None


def generate_explanations(
    student_profile: dict,
    recommendations: list[dict],
    *,
    use_cache: bool = True,
) -> dict:
    """Generate LLM explanations for top recommendations.

    Returns a dict with:
      "recommendation_explanations": { "1": str, ... }
      "cross_comparison": str
      "overall_guidance": str
      "_source": "groq" | "template" | "cache"
      "_fallback_reason": str (only present when not groq)
    """
    if not recommendations:
        return {
            "recommendation_explanations": {},
            "cross_comparison": "No recommendations to explain.",
            "overall_guidance": "Add interests to see personalized recommendations.",
            "_source": "empty",
        }

    # ── 0. LLM globally disabled ──────────────────────────────────────────
    if not settings.enable_llm:
        return _template_fallback(student_profile, recommendations, reason="llm_disabled")

    # ── 1. Cache check ────────────────────────────────────────────────────
    cache = get_cache()
    # Strip internal search keys from cache key (they shouldn't affect uniqueness)
    cache_recs = [{k: v for k, v in r.items() if not k.startswith("_")} for r in recommendations]
    cache_key = cache.make_key(student_profile, cache_recs)
    if use_cache:
        cached = cache.get(cache_key)
        if cached is not None:
            logger.debug("LLM cache hit for key %s…", cache_key[:8])
            return {**cached, "_source": "cache"}

    # ── 2. Rate limit check ───────────────────────────────────────────────
    limiter = get_rate_limiter()
    user_prompt = build_user_prompt(student_profile, recommendations)
    estimated = estimate_tokens(SYSTEM_PROMPT + user_prompt)
    status = limiter.check(estimated_tokens=estimated)
    if not status.allowed:
        logger.warning("Groq rate limit: %s — using template", status.reason)
        return _template_fallback(student_profile, recommendations, reason="rate_limited")

    # ── 3. API key check ──────────────────────────────────────────────────
    key = (settings.groq_api_key or "").strip()
    if not key:
        logger.info("GROQ_API_KEY not set — using template fallback. "
                    "Add a key from https://console.groq.com/keys to enable LLM.")
        return _template_fallback(student_profile, recommendations, reason="no_api_key")

    # ── 4. Groq API call ─────────────────────────────────────────────────
    try:
        from groq import Groq  # lazy import
        client = Groq(api_key=key)
        model = select_model("explain")
        logger.info("Calling Groq (%s) for %d recommendations…", model, len(recommendations))

        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.35,
            max_tokens=2500,
            response_format={"type": "json_object"},
            timeout=settings.groq_timeout_seconds,
        )

        if hasattr(response, "usage") and response.usage:
            limiter.record(response.usage.total_tokens or estimated)

        if not response.choices:
            return _template_fallback(student_profile, recommendations, reason="empty_response")

        content = response.choices[0].message.content or ""
        parsed = _try_parse_json(content)
        if parsed is None:
            logger.warning("Groq returned non-JSON — using template")
            return _template_fallback(student_profile, recommendations, reason="invalid_json")

        # Fill any missing keys with fallbacks
        if "recommendation_explanations" not in parsed:
            parsed["recommendation_explanations"] = {}
        if "cross_comparison" not in parsed:
            parsed["cross_comparison"] = build_template_comparison(recommendations)
        if "overall_guidance" not in parsed:
            parsed["overall_guidance"] = build_template_overall(student_profile, recommendations)

        # Cache for subsequent requests
        cache.set(cache_key, parsed)
        logger.info("Groq explanation generated successfully (source=groq)")
        return {**parsed, "_source": "groq"}

    except Exception as exc:
        logger.warning("Groq API error: %s: %s", type(exc).__name__, exc)
        return _template_fallback(
            student_profile, recommendations, reason=f"api_error:{type(exc).__name__}"
        )


def _template_fallback(
    student_profile: dict,
    recommendations: list[dict],
    reason: str,
) -> dict:
    """Deterministic template explanations — used whenever LLM is unavailable."""
    interests = student_profile.get("interests") or []
    if isinstance(interests, dict):
        interests = list(interests.keys())

    explanations: dict[str, str] = {}
    for i, r in enumerate(recommendations, 1):
        # Check if search snippets are available (still better than nothing)
        search = r.get("_search", {})
        search_hints = ""
        if search.get("placements", {}).get("summary"):
            search_hints = f" Recent data: {search['placements']['summary'][:100]}"

        explanations[str(i)] = build_template_explanation(
            institute=r.get("institute", ""),
            program=r.get("program_canonical", r.get("program", "")),
            interest_score=r.get("interest_score", 0),
            trend_score=r.get("trend_score", 0),
            quality_score=r.get("quality_score", 0),
            composite_score=r.get("composite_score", 0),
            band=r.get("band", ""),
            admission_prob=r.get("admission_probability", 0),
            interests=interests,
        ) + search_hints

    return {
        "recommendation_explanations": explanations,
        "cross_comparison": build_template_comparison(recommendations),
        "overall_guidance": build_template_overall(student_profile, recommendations),
        "_source": "template",
        "_fallback_reason": reason,
    }


def check_llm_status() -> dict:
    """Return current LLM configuration status (for /api/status endpoint)."""
    key = (settings.groq_api_key or "").strip()
    limiter = get_rate_limiter()
    return {
        "enabled": settings.enable_llm,
        "key_configured": bool(key),
        "key_preview": f"{key[:8]}…" if len(key) > 8 else "(not set)",
        "model": select_model("explain"),
        "rate_limiter": limiter.get_stats(),
    }
