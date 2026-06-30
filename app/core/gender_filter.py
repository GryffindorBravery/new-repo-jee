"""Gender Filter — Female Supernumerary Logic.

For female students:
  - Show both Gender-Neutral AND Female-only (Supernumerary) rows
  - Female-only rows are EXTRA seats, not displacing male students
  - When both exist for same (inst, prog, quota), surface supernumerary
    when its closing rank is significantly better (lower)

For male students:
  - Show ONLY Gender-Neutral rows (Female-only are not applicable)
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.data_loader import CutoffRow
from app.utils.constants import GENDER_FEMALE_ONLY, GENDER_NEUTRAL


@dataclass
class SupernumeraryComparison:
    """Side-by-side GN vs F-only for one (institute, program, quota)."""

    institute: str
    program: str
    quota: str
    gender_neutral_row: CutoffRow | None
    female_only_row: CutoffRow | None
    rank_advantage: int  # positive = female-only is easier (HIGHER closing rank)
    female_only_is_better: bool
    has_supernumerary: bool


def compare_gender_pools(
    rows: list[CutoffRow],
    institute: str,
    program: str,
    quota: str,
) -> SupernumeraryComparison:
    """Find GN and Female-only rows for a (institute, program, quota) tuple.

    Returns None for whichever gender pool doesn't exist.
    """
    gn_row = None
    fo_row = None
    for r in rows:
        if r.institute != institute or r.program != program or r.quota != quota:
            continue
        if r.gender == GENDER_NEUTRAL:
            gn_row = r
        elif r.gender == GENDER_FEMALE_ONLY:
            fo_row = r

    has_super = fo_row is not None
    rank_advantage = 0
    is_better = False
    if gn_row and fo_row:
        # Supernumerary seats relax the cutoff: a HIGHER female-only closing
        # rank means a female can be admitted with a worse rank than she'd need
        # in the gender-neutral pool → that is the advantage.
        rank_advantage = fo_row.closing_rank - gn_row.closing_rank
        is_better = rank_advantage > 0  # F-only closing > GN closing → easier

    return SupernumeraryComparison(
        institute=institute,
        program=program,
        quota=quota,
        gender_neutral_row=gn_row,
        female_only_row=fo_row,
        rank_advantage=rank_advantage,
        female_only_is_better=is_better,
        has_supernumerary=has_super,
    )


def filter_by_gender(
    rows: list[CutoffRow], gender: str
) -> list[CutoffRow]:
    """Apply gender filter to a list of rows.

    Male → only Gender-Neutral rows
    Female → both Gender-Neutral and Female-only rows
    """
    if gender == "Male":
        return [r for r in rows if r.gender == GENDER_NEUTRAL]
    elif gender == "Female":
        return [r for r in rows if r.gender in (GENDER_NEUTRAL, GENDER_FEMALE_ONLY)]
    # Unknown → GN only (safe default)
    return [r for r in rows if r.gender == GENDER_NEUTRAL]


def female_only_summary(comp: SupernumeraryComparison) -> str:
    """Human-readable summary for female students about supernumerary advantage."""
    if not comp.has_supernumerary:
        return ""
    if comp.female_only_is_better:
        return (
            f"🎯 Female-only (Supernumerary) is BETTER by "
            f"{comp.rank_advantage} ranks — you should prefer it. "
            f"Closing rank: {comp.female_only_row.closing_rank} vs "
            f"Gender-Neutral {comp.gender_neutral_row.closing_rank}."
        )
    return (
        f"Gender-Neutral is the better option here "
        f"({comp.gender_neutral_row.closing_rank} vs "
        f"Female-only {comp.female_only_row.closing_rank}). "
        f"Female-only row still shown as alternate."
    )
