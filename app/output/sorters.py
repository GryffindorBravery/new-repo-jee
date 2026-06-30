"""Sort functions for Section A and Section B outputs.

Centralized here so the "ordering rule" lives in one place and can be tested
independently of the route handler.
"""
from __future__ import annotations

from typing import Iterable

from app.api.schemas import SectionARow
from app.intelligence.interest_mapper import BranchScore


# Band ordering for Section A: REACH shown first (what they can fight for)
# within the same institute. DREAM shown last (safest, least aspirational).
BAND_ORDER_A: dict[str, int] = {
    "REACH": 0,
    "MODERATE": 1,
    "SAFE": 2,
    "DREAM": 3,
    "SUPPRESSED_DREAM": 4,
}


def sort_section_a(rows: list[SectionARow]) -> list[SectionARow]:
    """Sort Section A rows.

    Priority:
      1. institute_tier ascending (Old IITs first)
      2. branch_tier ascending (CSE first)
      3. band (REACH > MODERATE > SAFE > DREAM)
      4. rank_gap descending (closest-to-closing first)

    Args:
        rows: List of SectionARow to sort (in place is also fine)

    Returns:
        New sorted list (does not mutate input)
    """
    return sorted(
        rows,
        key=lambda r: (
            r.institute_tier,
            r.branch_tier,
            BAND_ORDER_A.get(r.band, 99),
            -r.rank_gap,
        ),
    )


def sort_section_b(branches: list[BranchScore]) -> list[BranchScore]:
    """Sort Section B interest_match entries by composite score.

    Priority:
      1. composite_score descending
      2. admission_probability descending (tiebreak)
      3. institute_tier ascending (tiebreak — prefer top IITs on ties)
    """
    return sorted(
        branches,
        key=lambda b: (-b.composite_score, -b.admission_probability, b.institute_tier),
    )
