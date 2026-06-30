"""Agent 3: Rank Filter / Band Classifier.

Given a student's rank and a program's opening/closing ranks, computes:
  - admission_probability (0.0 to 1.0, non-linear)
  - band: DREAM | SAFE | MODERATE | REACH | OUT
  - rank_gap: closing_rank - student_rank
  - volatility_flag: True (since we have single-year data)
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from app.utils.constants import (
    BAND_DREAM,
    BAND_MODERATE,
    BAND_OUT,
    BAND_REACH,
    BAND_SAFE,
    BAND_SUPPRESSED_DREAM,
    BAND_SUPPRESSED_OUT,
)


@dataclass
class BandResult:
    student_rank: int
    opening_rank: int
    closing_rank: int
    band: str
    admission_probability: float  # 0.0 to 1.0
    rank_gap: int  # closing_rank - student_rank (positive = safe, negative = beyond closing)
    volatility_flag: bool  # True for single-year data
    is_suppressed: bool  # hidden by default suppression rules

    @property
    def is_eligible(self) -> bool:
        """True when the student could plausibly be admitted.

        Eligible = not beyond the worst-admitted (closing) rank. OUT and
        SUPPRESSED_OUT are the only ineligible bands. A rank better than the
        opening rank is *over*-qualified — still eligible, just surfaced as
        DREAM / SUPPRESSED_DREAM (too safe).
        """
        return self.band not in (BAND_OUT, BAND_SUPPRESSED_OUT)


# Tunable defaults (can be overridden per request)
DEFAULT_TOLERANCE_BUFFER = 8000   # rank_gap > this → suppress_dream
DEFAULT_REACH_BUFFER = -2000      # rank_gap < this → suppress_out


def classify_band(
    student_rank: int,
    opening_rank: int,
    closing_rank: int,
    tolerance_buffer: int = DEFAULT_TOLERANCE_BUFFER,
    reach_buffer: int = DEFAULT_REACH_BUFFER,
) -> BandResult:
    """Classify a rank-vs-program-row into a band.

    Probability formula (non-linear):
        if rank < opening: p = 1.0  (better than the best allotted — guaranteed)
        if rank > closing: p = 0.0  (beyond worst allotted — out)
        else: p = ((closing - rank) / (closing - opening)) ^ 0.7

    Note on direction: a *lower* rank number is a stronger candidate. The
    opening rank is the best (lowest) admitted rank, the closing rank the worst
    (highest). So a student near the opening end is the safest (DREAM) and one
    near the closing end is the riskiest (REACH).

    Bands:
        DREAM    p ∈ [0.85, 1.0]   (very safe)
        SAFE     p ∈ [0.55, 0.85)
        MODERATE p ∈ [0.20, 0.55)
        REACH    p ∈ [0.00, 0.55)  (in range but risky, incl. p==0 at closing)
        OUT      rank beyond the closing rank (ineligible)
    """
    # Defensive: handle bad inputs
    if opening_rank <= 0 or closing_rank <= 0:
        return BandResult(
            student_rank=student_rank,
            opening_rank=opening_rank,
            closing_rank=closing_rank,
            band=BAND_OUT,
            admission_probability=0.0,
            rank_gap=closing_rank - student_rank,
            volatility_flag=True,
            is_suppressed=True,
        )

    # Avoid divide-by-zero if open == close (single-seat or fully allocated)
    if closing_rank <= opening_rank:
        p = 1.0 if student_rank <= closing_rank else 0.0
    else:
        if student_rank < opening_rank:
            p = 1.0  # over-qualified: better than the best allotted → guaranteed
        elif student_rank > closing_rank:
            p = 0.0  # beyond the worst allotted → out of range
        else:
            # Advanced non-linear: Sigmoid (logistic) curve for robust probability modeling
            # position is 1 at opening rank (safest), 0 at closing rank (riskiest)
            position = (closing_rank - student_rank) / (closing_rank - opening_rank)
            # Maps position [0, 1] to x [-3, 3] -> p [0.05, 0.95]
            p_raw = 1.0 / (1.0 + math.exp(-6.0 * (position - 0.5)))
            p = round(p_raw, 3)

    rank_gap = closing_rank - student_rank

    # Out-of-range is decided by *range membership*, not by p: a student exactly
    # at the closing rank has p==0 yet was admissible (REACH), so only ranks
    # strictly beyond the closing rank are OUT.
    out_of_range = student_rank > closing_rank

    # Band assignment
    if out_of_range:
        band = BAND_OUT
    elif p >= 0.85:
        band = BAND_DREAM
    elif p >= 0.55:
        band = BAND_SAFE
    elif p >= 0.20:
        band = BAND_MODERATE
    else:
        band = BAND_REACH

    # Suppression logic. An OUT row can only ever be suppressed to
    # SUPPRESSED_OUT (too hard) — it must never be promoted into a visible
    # "too-safe" band. A too-safe (huge positive gap) in-range row is hidden as
    # SUPPRESSED_DREAM.
    is_suppressed = False
    if out_of_range:
        if rank_gap < reach_buffer:
            band = BAND_SUPPRESSED_OUT
            is_suppressed = True
    elif rank_gap > tolerance_buffer:
        band = BAND_SUPPRESSED_DREAM
        is_suppressed = True

    return BandResult(
        student_rank=student_rank,
        opening_rank=opening_rank,
        closing_rank=closing_rank,
        band=band,
        admission_probability=p,
        rank_gap=rank_gap,
        volatility_flag=True,  # Single-year data
        is_suppressed=is_suppressed,
    )


def filter_eligible_only(
    student_rank: int, rows: list[dict]
) -> list[dict]:
    """Convenience: filter rows where student is eligible.

    Each input row must have 'opening_rank' and 'closing_rank'.
    Returns rows with 'band' and 'probability' added.
    """
    eligible = []
    for row in rows:
        result = classify_band(
            student_rank, row["opening_rank"], row["closing_rank"]
        )
        if result.is_eligible:
            new_row = dict(row)
            new_row["band"] = result.band
            new_row["probability"] = result.admission_probability
            new_row["rank_gap"] = result.rank_gap
            eligible.append(new_row)
    return eligible
