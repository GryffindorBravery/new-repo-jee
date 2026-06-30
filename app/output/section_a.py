"""Section A assembler: turns raw CutoffRow + band classification into SectionARow."""
from __future__ import annotations

from app.api.schemas import SectionARow
from app.core.data_loader import CutoffRow
from app.core.rank_filter import BandResult
from app.core.state_mapper import get_state
from app.core.tier_ranker import branch_tier, institute_tier
from app.utils.constants import normalize_program_name


def build_section_a_row(
    row: CutoffRow,
    band_result: BandResult,
    rank_used: int,
) -> SectionARow:
    """Convert one CutoffRow + its band classification into a SectionARow.

    Args:
        row: The raw cutoff data row
        band_result: Result of classify_band for this row
        rank_used: The student's rank that was used for matching
            (jee_adv_rank for IITs, jee_mains_rank otherwise)
    """
    return SectionARow(
        institute=row.institute,
        institute_tier=institute_tier(row.institute),
        institute_state=get_state(row.institute),
        program=row.program,
        program_canonical=normalize_program_name(row.program),
        branch_tier=branch_tier(row.program),
        quota=row.quota,
        gender=row.gender,
        opening_rank=row.opening_rank,
        closing_rank=row.closing_rank,
        rank_used=rank_used,
        rank_gap=band_result.rank_gap,
        band=band_result.band,
        admission_probability=band_result.admission_probability,
        is_supernumerary="Female-only" in row.gender,
        is_suppressed=band_result.is_suppressed,
    )


def should_include_in_section_a(
    band_result: BandResult,
    include_suppressed: bool,
) -> bool:
    """Decide whether a band-classified row should appear in Section A.

    Rules:
      - OUT and SUPPRESSED_OUT rows are always excluded (out of reach)
      - Suppressed "too safe" rows are excluded unless include_suppressed=True
      - All other bands (DREAM/SAFE/MODERATE/REACH/SUPPRESSED_DREAM) are included
    """
    if band_result.band in ("OUT", "SUPPRESSED_OUT"):
        return False
    if band_result.is_suppressed and not include_suppressed:
        return False
    return True
