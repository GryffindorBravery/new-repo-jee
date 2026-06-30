"""JoSAA Choice List Generator.

Given a list of (institute, program, quota) picks from the user, generates
a properly-ordered choice list for JoSAA counselling, following the
REACH-first / SAFE-last strategy.

JoSAA uses a modified Gale-Shapley stable-matching algorithm. Order matters
in your choice list — first preference is allocated first if rank qualifies.
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass
class ChoiceEntry:
    choice_number: int
    institute: str
    program: str
    quota: str
    gender: str
    priority_tier: str  # "REACH", "MODERATE", "SAFE", "BACKUP"
    rationale: str


def _band_for_priority(band: str) -> str:
    """Map band classification to JoSAA priority tier."""
    mapping = {
        "REACH": "REACH",       # Aspirational — try first
        "MODERATE": "MODERATE", # Competitive — try
        "SAFE": "SAFE",         # Almost certain
        "DREAM": "SAFE",        # Very safe (treat as SAFE)
        "SUPPRESSED_DREAM": "SAFE",
    }
    return mapping.get(band, "BACKUP")


def generate_choice_list(
    selected: list[dict],
    jee_mains_rank: int | None = None,
    jee_adv_rank: int | None = None,
) -> list[dict]:
    """Generate JoSAA-ordered choice list from user's selected options.

    Args:
        selected: List of dicts with keys: institute, program, quota, gender, band,
                  admission_probability, rank_gap
        jee_mains_rank / jee_adv_rank: For context in output

    Returns:
        List of ChoiceEntry dicts, ordered by priority (REACH first, SAFE last).
    """
    # Categorize each selection
    entries: list[dict] = []
    for s in selected:
        band = s.get("band", "SAFE")
        prob = s.get("admission_probability", 0)
        priority = _band_for_priority(band)
        rationale = (
            f"Band={band}, admission probability {prob*100:.0f}%. "
            f"Rank gap {s.get('rank_gap', '?')}."
        )
        entries.append({
            "institute": s.get("institute", ""),
            "program": s.get("program_canonical", s.get("program", "")),
            "quota": s.get("quota", ""),
            "gender": s.get("gender", ""),
            "priority_tier": priority,
            "rationale": rationale,
            "_sort_key": (
                {"REACH": 0, "MODERATE": 1, "SAFE": 2, "BACKUP": 3}.get(priority, 3),
                -prob,  # higher prob first within tier
            ),
        })

    # Sort: REACH first, then MODERATE, then SAFE; within tier higher prob first
    entries.sort(key=lambda e: (e["_sort_key"][0], e["_sort_key"][1]))

    # Assign choice numbers (1-indexed) and drop the helper sort_key
    out = []
    for i, e in enumerate(entries, 1):
        out.append({
            "choice_number": i,
            "institute": e["institute"],
            "program": e["program"],
            "quota": e["quota"],
            "gender": e["gender"],
            "priority_tier": e["priority_tier"],
            "rationale": e["rationale"],
        })

    return out


def suggest_choice_count(jee_mains_rank: int | None, jee_adv_rank: int | None) -> int:
    """Recommend how many choices a student should fill in JoSAA.

    JoSAA recommends 80-120 choices for optimal allocation coverage.
    More competitive rank → can fill more safely. Lower rank → fewer needed.
    """
    if jee_adv_rank and jee_adv_rank <= 5000:
        return 120  # Top ranker can fill max choices
    if jee_adv_rank and jee_adv_rank <= 20000:
        return 100
    if jee_mains_rank and jee_mains_rank <= 20000:
        return 80
    if jee_mains_rank and jee_mains_rank <= 50000:
        return 60
    return 40  # Lower ranks, fewer realistic options
