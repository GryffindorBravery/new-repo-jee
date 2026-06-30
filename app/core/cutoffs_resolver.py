"""Hybrid static + dynamic (LLM) column resolver for cutoffs-data uploads.

The upload feature lets an admin/user replace the app's reference cutoffs
dataset (data/JEE_2025_Cutoffs.xlsx) with a new file in the same shape:

    Institute, Academic Program Name, Quota, Seat Type, Gender,
    Opening Rank, Closing Rank

Real-world exports vary in header naming ("Institute Name", "College",
"Program", "Branch", "Category", "Round Quota", "Open Rank", "OR", "CR",
etc.), so resolution happens in two tiers, same philosophy as the rest of
this codebase's LLM usage (deterministic first, LLM only when needed,
always with a graceful fallback):

  1. STATIC  — alias/synonym + fuzzy string matching. No network call, free,
     instant. Resolves the overwhelming majority of real-world header
     variants used by JoSAA-style cutoff exports.

  2. DYNAMIC — for any required column static matching could *not*
     confidently resolve, the unresolved headers (+ a few sample values) are
     handed to the existing Groq LLM client to semantically decide the
     mapping. Degrades gracefully (no API key / rate-limited / network
     error -> column stays unresolved, caller raises a clear error) — it
     never crashes the request.

This module also detects the inverse confusion case: a *student-rank* file
(jee_mains_rank / gender / home_state per row) uploaded here by mistake, and
raises a specific, friendly error pointing at /predict instead.
"""
from __future__ import annotations

import difflib
import json
import logging
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from app.config import settings

logger = logging.getLogger(__name__)

# ── Schema definition (matches app/core/data_loader._load_cutoffs_df) ──────

REQUIRED_FIELDS = (
    "institute",
    "program",
    "quota",
    "seat_type",
    "gender",
    "opening_rank",
    "closing_rank",
)

# Canonical column name expected by data_loader.py for each logical field.
CANONICAL_COLUMN = {
    "institute": "Institute",
    "program": "Academic Program Name",
    "quota": "Quota",
    "seat_type": "Seat Type",
    "gender": "Gender",
    "opening_rank": "Opening Rank",
    "closing_rank": "Closing Rank",
}

FIELD_ALIASES: dict[str, set[str]] = {
    "institute": {
        "institute", "institute_name", "college", "college_name",
        "institution", "institution_name", "campus", "iit_nit_name",
    },
    "program": {
        "academic_program_name", "program", "program_name", "branch",
        "branch_name", "course", "course_name", "specialization",
        "department", "stream",
    },
    "quota": {
        "quota", "round_quota", "quota_type", "quota_code",
    },
    "seat_type": {
        "seat_type", "seat_category", "category", "reservation_category",
        "reservation_type",
    },
    "gender": {
        "gender", "gender_pool", "sex", "seat_gender", "gender_type",
    },
    "opening_rank": {
        "opening_rank", "open_rank", "or", "opening_cutoff",
        "open_cutoff", "min_rank", "starting_rank",
    },
    "closing_rank": {
        "closing_rank", "close_rank", "cr", "closing_cutoff",
        "close_cutoff", "max_rank", "last_rank", "cutoff_rank", "cutoff",
    },
}

# Header strings that strongly indicate this is a *student-rank* upload
# (the old per-student bulk-predict format), not a cutoffs reference file.
STUDENT_FILE_SIGNATURE = {
    "jee_mains_rank", "jee_adv_rank", "home_state", "mains_rank",
    "student_name", "applicant_name", "candidate_name",
}

FUZZY_MATCH_THRESHOLD = 0.78


@dataclass
class ColumnResolution:
    """Outcome of resolving an uploaded cutoffs file's columns to the schema."""

    mapping: dict[str, str] = field(default_factory=dict)        # field -> original column name
    method: dict[str, str] = field(default_factory=dict)         # field -> "static" | "llm"
    unresolved_required: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)
    is_student_file: bool = False
    llm_used: bool = False
    llm_source: str | None = None  # "groq" | "no_api_key" | "rate_limited" | "error" | None

    @property
    def ok(self) -> bool:
        return not self.unresolved_required and not self.is_student_file


def _normalize_header(h: str) -> str:
    h = str(h).strip().lower()
    h = re.sub(r"[^\w]+", "_", h)
    h = re.sub(r"_+", "_", h).strip("_")
    return h


def _static_match(normalized_headers: list[str]) -> dict[str, str]:
    """Exact alias match first, then fuzzy match. Returns field -> normalized header."""
    resolved: dict[str, str] = {}
    remaining = list(normalized_headers)

    for field_name, aliases in FIELD_ALIASES.items():
        for h in remaining:
            if h in aliases:
                resolved[field_name] = h
                break
        if field_name in resolved:
            remaining.remove(resolved[field_name])

    for field_name, aliases in FIELD_ALIASES.items():
        if field_name in resolved or not remaining:
            continue
        best_header, best_score = None, 0.0
        for h in remaining:
            for alias in aliases:
                score = difflib.SequenceMatcher(None, h, alias).ratio()
                if score > best_score:
                    best_header, best_score = h, score
        if best_header and best_score >= FUZZY_MATCH_THRESHOLD:
            resolved[field_name] = best_header
            remaining.remove(best_header)

    return resolved


def _detect_student_file(normalized_headers: set[str]) -> bool:
    return len(normalized_headers & STUDENT_FILE_SIGNATURE) >= 1


def _llm_resolve_columns(
    unresolved_fields: list[str],
    candidate_headers: list[str],
    sample_rows: list[dict[str, Any]],
) -> tuple[dict[str, str], str]:
    """Ask the Groq LLM to semantically map leftover headers to schema fields.

    Mirrors app/llm/groq_client.py's call shape/error handling so behavior is
    consistent with the rest of the app. Never raises.
    """
    empty: dict[str, str] = {}

    if not settings.enable_llm:
        return empty, "llm_disabled"

    key = (settings.groq_api_key or "").strip()
    if not key:
        return empty, "no_api_key"

    from app.llm.model_router import estimate_tokens, select_model
    from app.llm.rate_limiter import get_rate_limiter

    system_prompt = (
        "You are a strict data-mapping assistant for a JEE (Indian engineering "
        "entrance exam) college-cutoffs dataset. You will be given spreadsheet "
        "column headers (with sample values) and a list of logical fields that "
        "still need to be matched to one of those headers. Map each logical "
        "field to the SINGLE best-matching header, or omit the field if no "
        "header plausibly represents it. Never invent headers not in the list. "
        "Respond ONLY with compact JSON: {\"mapping\": {\"<field>\": \"<header>\"}}. "
        "No prose, no markdown fences."
    )

    field_descriptions = {
        "institute": "the institute/college name (e.g. IIT Bombay, NIT Trichy)",
        "program": "the academic program / branch / course name (e.g. Computer Science and Engineering)",
        "quota": "the admission quota code (e.g. AI, HS, OS, JK, LA, GO)",
        "seat_type": "the seat reservation category (e.g. OPEN, OBC-NCL, SC, ST, EWS)",
        "gender": "the gender pool for the seat (e.g. Gender-Neutral, Female-only)",
        "opening_rank": "the opening (best/lowest) rank for this seat in the counselling round",
        "closing_rank": "the closing (worst/highest) rank for this seat in the counselling round",
    }

    payload = {
        "logical_fields_to_resolve": [
            {"field": f, "description": field_descriptions.get(f, f)} for f in unresolved_fields
        ],
        "available_headers": candidate_headers,
        "sample_rows": sample_rows[:3],
    }
    user_prompt = "Map these logical fields to the best matching header.\n\n" + json.dumps(payload, default=str)

    limiter = get_rate_limiter()
    estimated = estimate_tokens(system_prompt + user_prompt)
    status = limiter.check(estimated_tokens=estimated)
    if not status.allowed:
        logger.warning("Groq rate limit during cutoffs column resolution: %s", status.reason)
        return empty, "rate_limited"

    try:
        from groq import Groq  # lazy import, mirrors groq_client.py

        client = Groq(api_key=key)
        model = select_model("classify")
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=0.0,
            max_tokens=400,
            response_format={"type": "json_object"},
            timeout=settings.groq_timeout_seconds,
        )

        if hasattr(response, "usage") and response.usage:
            limiter.record(response.usage.total_tokens or estimated)

        if not response.choices:
            return empty, "empty_response"

        content = response.choices[0].message.content or ""
        text = content.strip()
        if text.startswith("```"):
            lines = text.split("\n")
            text = "\n".join(lines[1:])
            if text.endswith("```"):
                text = text[:-3].strip()

        parsed = json.loads(text)
        mapping = parsed.get("mapping", {})

        valid_headers = set(candidate_headers)
        clean: dict[str, str] = {}
        for f, h in mapping.items():
            if f in unresolved_fields and h in valid_headers:
                clean[f] = h
        return clean, "groq"

    except Exception as exc:  # noqa: BLE001 - mirrors groq_client.py's broad catch
        logger.warning("Groq cutoffs column-resolution error: %s: %s", type(exc).__name__, exc)
        return empty, f"api_error:{type(exc).__name__}"


def resolve_cutoffs_columns(df: pd.DataFrame, *, use_llm: bool = True) -> ColumnResolution:
    """Resolve a raw uploaded cutoffs DataFrame's columns to the schema."""
    original_headers = [str(c) for c in df.columns]
    normalized_headers = [_normalize_header(c) for c in original_headers]
    norm_to_orig = dict(zip(normalized_headers, original_headers))

    result = ColumnResolution()

    # 0. Wrong-file detection: per-student rank file uploaded by mistake.
    if _detect_student_file(set(normalized_headers)):
        result.is_student_file = True
        result.unresolved_required = list(REQUIRED_FIELDS)
        result.notes.append(
            "This file looks like a per-student rank list (jee_mains_rank / "
            "gender / home_state), not a cutoffs reference table. This page "
            "updates the institute cutoffs dataset used for predictions — to "
            "get predictions for a student, use the main Predict page instead."
        )
        return result

    # 1. Static pass.
    static_resolved = _static_match(normalized_headers)
    for f, norm_h in static_resolved.items():
        result.mapping[f] = norm_to_orig[norm_h]
        result.method[f] = "static"

    unresolved = [f for f in REQUIRED_FIELDS if f not in result.mapping]

    # 2. Dynamic pass for anything still missing.
    if unresolved and use_llm:
        leftover_headers = [
            norm_to_orig[h] for h in normalized_headers if norm_to_orig[h] not in result.mapping.values()
        ]
        if leftover_headers:
            sample_rows = df[leftover_headers].head(3).to_dict("records")
            llm_mapping, source = _llm_resolve_columns(unresolved, leftover_headers, sample_rows)
            result.llm_used = True
            result.llm_source = source
            for f, header in llm_mapping.items():
                result.mapping[f] = header
                result.method[f] = "llm"
                result.notes.append(f"Mapped '{header}' \u2192 {f} using AI-assisted matching.")

    result.unresolved_required = [f for f in REQUIRED_FIELDS if f not in result.mapping]

    if result.unresolved_required:
        result.notes.append(
            "Could not confidently identify column(s) for: "
            + ", ".join(result.unresolved_required)
            + ". Available columns: "
            + ", ".join(original_headers)
        )

    return result


def rename_to_canonical(df: pd.DataFrame, resolution: ColumnResolution) -> pd.DataFrame:
    """Return a copy of df with columns renamed to the canonical schema names
    expected by app.core.data_loader, keeping only the resolved + extra columns.
    """
    rename_map = {
        original_col: CANONICAL_COLUMN[field_name]
        for field_name, original_col in resolution.mapping.items()
    }
    out = df.rename(columns=rename_map)
    canonical_cols = list(CANONICAL_COLUMN.values())
    return out[canonical_cols]
