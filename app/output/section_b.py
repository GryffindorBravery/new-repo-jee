"""Section B assembler: interest_match + supernumerary opportunities.

Section B is NEVER mixed with Section A — different sort, different data shape,
different intent (recommendation vs eligibility).
"""
from __future__ import annotations

from app.api.schemas import SectionARow
from app.core.tier_ranker import institute_tier
from app.intelligence.interest_mapper import top_interest_recommendations


INTEREST_ALIASES = {
    # Common shorthand → canonical cluster ids
    "coding": "tech_builder",
    "code": "tech_builder",
    "programming": "tech_builder",
    "software": "tech_builder",
    "ai": "ai_research",
    "ai_ml": "ai_research",
    "ml": "ai_research",
    "machine_learning": "ai_research",
    "data": "data",
    "data_science": "data",
    "research": "researcher",
    "phd": "researcher",
    "academia": "researcher",
    "mba": "leader",
    "management": "leader",
    "business": "leader",
    "finance": "leader",
    "hardware": "semiconductor",
    "vlsi": "semiconductor",
    "chip_design": "semiconductor",
    "robotics": "robotics",
    "ev": "energy",
    "renewable": "energy",
    "biomedical": "biomedical",
    "healthcare": "biomedical",
    "core": "core_engineering",
    "mechanical": "core_engineering",
    "civil": "core_engineering",
}


def normalize_interest_keys(raw_interests: list[str]) -> list[str]:
    """Map common shorthand (coding, ai_ml, vlsi...) to canonical cluster ids."""
    out: list[str] = []
    for raw in raw_interests:
        key = raw.strip().lower().replace("-", "_").replace(" ", "_")
        canonical = INTEREST_ALIASES.get(key, key)
        out.append(canonical)
    return out


def build_interest_match_entries(
    candidates: list[SectionARow],
    interests: list[str],
    home_state: str | None = None,
    n: int = 5,
) -> list[dict]:
    """Build Section B interest_match entries from Section A candidates.

    Uses ALL eligible candidates (not just the displayed slice) so the best
    interest matches can be found across the full result set.
    """
    if not interests:
        return []

    normalized = normalize_interest_keys(interests)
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
    top = top_interest_recommendations(
        candidate_dicts, normalized, home_state=home_state, n=n,
    )
    return [
        {"type": "interest_match", "rank": i, **br.to_dict()}
        for i, br in enumerate(top, 1)
    ]


def build_supernumerary_entries(
    candidates: list[SectionARow],
    home_state: str,
    n: int = 5,
) -> list[dict]:
    """Build Section B supernumerary opportunity entries for female students.

    For each female student, finds the best (institute, program, quota) tuples
    where the Female-only (supernumerary) closing rank is meaningfully different
    from the Gender-Neutral closing rank.
    """
    # Track unique (institute, program, quota) tuples that have both pools
    from collections import defaultdict
    by_key: dict[tuple, dict] = defaultdict(dict)
    for c in candidates:
        key = (c.institute, c.program_canonical, c.quota)
        by_key[key][c.gender] = c

    opportunities: list[dict] = []
    seen_institutes: set[str] = set()

    GN = "Gender-Neutral"
    FO = "Female-only (including Supernumerary)"

    def _advantage(k: tuple) -> int:
        """Female-only advantage: HIGHER female-only closing rank = easier."""
        pools = by_key[k]
        gn = pools.get(GN)
        fo = pools.get(FO)
        if not gn or not fo:
            return 0
        return fo.closing_rank - gn.closing_rank

    # Sort by institute tier (best first), then by largest female advantage first.
    sorted_keys = sorted(
        by_key.keys(),
        key=lambda k: (institute_tier(k[0]), -_advantage(k)),
    )

    for inst, prog, quota in sorted_keys:
        if inst in seen_institutes:
            continue
        pools = by_key[(inst, prog, quota)]
        if FO not in pools or GN not in pools:
            continue
        seen_institutes.add(inst)

        gn = pools[GN]
        fo = pools[FO]
        advantage = fo.closing_rank - gn.closing_rank
        is_better = advantage > 0

        opportunities.append({
            "type": "supernumerary",
            "institute": inst,
            "program": prog,
            "quota": quota,
            "gender_neutral_closing": gn.closing_rank,
            "female_only_closing": fo.closing_rank,
            "rank_advantage": advantage,
            "is_better": is_better,
            "recommendation": (
                "PREFER Female-only (supernumerary)" if is_better
                else "Gender-Neutral is the safer choice"
            ),
        })

        if len(opportunities) >= n:
            break

    return opportunities
