"""Interest Mapper: scores branches against student interest vector.

Uses the deterministic branch_interest_matrix.json — no LLM, fully explainable.

Composite scoring (from V3 plan):
    COMPOSITE = 0.35 * interest + 0.25 * admission_prob + 0.20 * trend + 0.15 * quality + 0.05 * geo
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Optional

from app.config import settings
from app.core.data_loader import get_bundle
from app.core.state_mapper import get_state, is_home_state
from app.core.tier_ranker import branch_tier, institute_tier
from app.utils.constants import canonical_branch

logger = logging.getLogger(__name__)


@dataclass
class BranchScore:
    """Interest + composite score for a (institute, program) pair."""

    institute: str
    program: str
    program_canonical: str
    quota: str
    gender: str
    institute_tier: int
    branch_tier: int
    admission_probability: float
    interest_score: float  # 0.0 to 1.0 — alignment to user's interests
    trend_score: float     # 0.0 to 1.0 — branch market trend
    quality_score: float   # 0.0 to 1.0 — institute NIRF-derived quality
    geo_score: float       # 0.0 to 1.0 — geographic fit (1.0 default)
    composite_score: float # weighted composite

    def to_dict(self) -> dict:
        return {
            "institute": self.institute,
            "program": self.program,
            "program_canonical": self.program_canonical,
            "quota": self.quota,
            "gender": self.gender,
            "institute_tier": self.institute_tier,
            "branch_tier": self.branch_tier,
            "admission_probability": round(self.admission_probability, 3),
            "interest_score": round(self.interest_score, 3),
            "trend_score": round(self.trend_score, 3),
            "quality_score": round(self.quality_score, 3),
            "geo_score": round(self.geo_score, 3),
            "composite_score": round(self.composite_score, 3),
        }


def _interest_score_for_branch(
    canonical_program: str,
    interest_vector: dict[str, float],
) -> float:
    """Compute interest alignment score for a single branch.

    Args:
        canonical_program: Normalized program name (e.g. 'Computer Science and Engineering')
        interest_vector: {cluster_id: weight} (e.g. {'tech_builder': 0.6, 'ai_research': 0.4})

    Returns:
        Score in [0.0, 1.0] representing interest alignment.
    """
    if not interest_vector:
        return 0.0
    bundle = get_bundle()
    branch_scores = bundle.branch_interest.get(canonical_program, {})
    if not branch_scores:
        return 0.0

    # Weighted sum of (cluster_score × cluster_weight) / sum(weights)
    total_weight = sum(max(0.0, w) for w in interest_vector.values())
    if total_weight == 0:
        return 0.0

    score_sum = 0.0
    for cluster, weight in interest_vector.items():
        if weight <= 0:
            continue
        cluster_score = branch_scores.get(cluster, 0.0)
        score_sum += cluster_score * weight

    return min(1.0, score_sum / total_weight)


def _trend_score_for_branch(canonical_program: str) -> float:
    """Get market trend score for a branch from trend_signals.json."""
    bundle = get_bundle()
    signal = bundle.trend_signals.get(canonical_program)
    if not signal:
        return 0.5  # neutral default for unknown branches
    return float(signal.get("trend_score", 0.5))


def _quality_score_for_institute(institute: str) -> float:
    """Convert NIRF rank into 0.0-1.0 quality score.

    NIRF rank 1 → 1.0
    NIRF rank 50 → 0.5
    NIRF rank 100+ → 0.1
    Unknown institute → 0.5 (neutral)
    """
    bundle = get_bundle()
    nirf_entry = bundle.get_nirf(institute)
    if not nirf_entry:
        return 0.5
    rank = nirf_entry.get("nirf_rank")
    if not rank or rank <= 0:
        return 0.5
    # Linear interpolation: rank 1 = 1.0, rank 100 = 0.1
    score = max(0.1, 1.0 - (rank - 1) / 111.0)
    return round(score, 3)


def _geo_score_for_institute(institute: str, home_state: str | None) -> float:
    """Geographic preference score.

    Assigns a slight boost (1.0 vs 0.85) to institutes within the student's home state.
    """
    if not home_state:
        return 1.0
    
    if is_home_state(institute, home_state):
        return 1.0
        
    return 0.85


def score_eligible_rows(
    rows: list[dict],
    interests: list[str] | dict[str, float],
    home_state: str | None = None,
) -> list[BranchScore]:
    """Score a list of eligible Section A rows with interest + trend + quality.

    Args:
        rows: List of SectionARow-like dicts (must have institute, program_canonical,
              quota, gender, admission_probability, institute_tier, branch_tier)
        interests: Either a list of cluster ids (uniform weight) or a dict {cluster: weight}
        home_state: Optional student home state for geo scoring

    Returns:
        List of BranchScore, sorted by composite_score descending
    """
    # Normalize interests to vector
    if isinstance(interests, list):
        interest_vector = {c: 1.0 for c in interests}
    else:
        interest_vector = interests

    scored: list[BranchScore] = []
    for row in rows:
        canonical = row.get("program_canonical", "") or row.get("program", "")
        # Resolve to a matrix-aligned branch for interest/trend scoring (handles
        # dual-degree, MBA-combo, specialisation and campus-prefixed names).
        matrix_branch = canonical_branch(row.get("program", "") or canonical)

        interest_score = _interest_score_for_branch(matrix_branch, interest_vector)
        trend_score = _trend_score_for_branch(matrix_branch)
        quality_score = _quality_score_for_institute(row["institute"])
        geo_score = _geo_score_for_institute(row["institute"], home_state)

        # Composite using configurable weights
        composite = (
            settings.weight_interest * interest_score
            + settings.weight_rank_fit * float(row.get("admission_probability", 0.0))
            + settings.weight_trend * trend_score
            + settings.weight_quality * quality_score
            + settings.weight_geo * geo_score
        )

        scored.append(BranchScore(
            institute=row["institute"],
            program=row["program"],
            program_canonical=canonical,
            quota=row.get("quota", ""),
            gender=row.get("gender", ""),
            institute_tier=row.get("institute_tier", institute_tier(row["institute"])),
            branch_tier=row.get("branch_tier", branch_tier(row["program"])),
            admission_probability=float(row.get("admission_probability", 0.0)),
            interest_score=interest_score,
            trend_score=trend_score,
            quality_score=quality_score,
            geo_score=geo_score,
            composite_score=composite,
        ))

    # Sort by composite desc, tiebreak by admission_prob desc, then institute_tier asc
    scored.sort(key=lambda s: (-s.composite_score, -s.admission_probability, s.institute_tier))
    return scored


def top_interest_recommendations(
    rows: list[dict],
    interests: list[str] | dict[str, float],
    home_state: str | None = None,
    n: int = 5,
    min_interest_score: float = 0.15,
) -> list[BranchScore]:
    """Return top-N interest-aligned recommendations.

    Filters out rows with very low interest score (unless interests list is empty,
    in which case it returns top-N by composite alone).
    """
    scored = score_eligible_rows(rows, interests, home_state)
    if not interests:
        return scored[:n]
    # Filter for minimum interest alignment
    filtered = [s for s in scored if s.interest_score >= min_interest_score]
    return filtered[:n]
