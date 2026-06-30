"""Agent 2: Quota Router.

Given a student's profile and an institute, returns the applicable quota
rows (quota + gender pool) to consider.

Rules:
  - IITs → only AI (All India), both genders get Gender-Neutral rows
  - NITs → HS if home_state matches, else OS. JK/LA/GO are special.
  - IIITs → mostly AI quota, both genders
  - GFTIs → mixed, depend on institute
  - Male → only Gender-Neutral rows
  - Female → both Gender-Neutral AND Female-only (Supernumerary)
"""
from __future__ import annotations

from dataclasses import dataclass

from app.core.data_loader import CutoffRow, get_bundle
from app.core.institute_classifier import classify
from app.core.state_mapper import is_home_state
from app.utils.constants import (
    GENDER_FEMALE_ONLY,
    GENDER_NEUTRAL,
    INST_TYPE_GFTI,
    INST_TYPE_IIT,
    INST_TYPE_IIIT,
    INST_TYPE_NIT,
)

# A few NITs use a region-specific code in place of the generic "HS" home quota:
#   NIT Srinagar (J&K) → JK home seats + LA (Ladakh) seats
#   NIT Goa            → GO (Goa) home seats
# A student from these regions uses the special code as their home quota.
SPECIAL_HOME_QUOTA = {
    "Jammu and Kashmir": "JK",
    "Ladakh": "LA",
    "Goa": "GO",
}


def _nit_applicable_quotas(
    institute: str, home_state: str, inst_quotas: set[str]
) -> list[str]:
    """Pick the quota codes a student may use at a specific NIT.

    Home-state student → the institute's home pool (HS, or the region code
    JK/LA/GO when that is what the NIT actually offers). Otherwise → OS, plus
    the student's special-region code if the NIT offers it (e.g. a Ladakh
    student at NIT Srinagar can use LA seats).
    """
    special = SPECIAL_HOME_QUOTA.get(home_state)
    home = is_home_state(institute, home_state)

    if home:
        code = special if (special and special in inst_quotas) else "HS"
        if code in inst_quotas:
            return [code]
        # Institute has no recognisable home pool — fall through to OS.

    quotas: list[str] = []
    if special and special in inst_quotas:
        quotas.append(special)
    if "OS" in inst_quotas:
        quotas.append("OS")
    if not quotas:
        quotas = sorted(inst_quotas) if inst_quotas else ["OS"]
    return quotas


@dataclass
class QuotaFilter:
    """Describes which (quota, gender) combinations are applicable."""

    institute: str
    inst_type: str
    applicable_quotas: list[str]
    applicable_genders: list[str]
    is_supernumerary_applicable: bool  # Female-only supernumerary rows

    def matches(self, row: CutoffRow) -> bool:
        return (
            row.quota in self.applicable_quotas
            and row.gender in self.applicable_genders
        )


def compute_filter(
    institute: str,
    gender: str,
    home_state: str,
    is_pwd: bool = False,  # reserved for future
) -> QuotaFilter:
    """Compute the quota filter for a student at a specific institute.

    Args:
        institute: Full institute name
        gender: 'Male' or 'Female'
        home_state: Student's home state (where they did Class 12)
        is_pwd: Whether student is Person with Disability

    Returns:
        QuotaFilter describing applicable quotas and gender pools.
    """
    inst_type = classify(institute)
    bundle = get_bundle()

    # Determine applicable quotas by institute type
    if inst_type == INST_TYPE_IIT:
        applicable_quotas = ["AI"]
        # IITs have AI only
    elif inst_type == INST_TYPE_NIT:
        applicable_quotas = _nit_applicable_quotas(
            institute, home_state, bundle.get_quota_set(institute)
        )
    elif inst_type == INST_TYPE_IIIT:
        # Most IIITs are All-India; a few also carry HS/OS rows — honour those.
        all_quotas = bundle.get_quota_set(institute)
        if all_quotas and "AI" not in all_quotas:
            applicable_quotas = _nit_applicable_quotas(institute, home_state, all_quotas)
        else:
            applicable_quotas = ["AI"]
    else:  # GFTI_OTHER
        # GFTIs vary: most are AI; some add HS/OS. Offer AI to everyone where it
        # exists, plus the appropriate home/other-state pool.
        all_quotas = bundle.get_quota_set(institute)
        if not all_quotas:
            applicable_quotas = ["AI"]
        else:
            applicable_quotas = []
            if is_home_state(institute, home_state) and "HS" in all_quotas:
                applicable_quotas.append("HS")
            elif "OS" in all_quotas:
                applicable_quotas.append("OS")
            if "AI" in all_quotas:
                applicable_quotas.append("AI")
            if not applicable_quotas:
                applicable_quotas = sorted(all_quotas)

    # Gender mapping
    if gender == "Male":
        applicable_genders = [GENDER_NEUTRAL]
        is_super = False
    elif gender == "Female":
        applicable_genders = [GENDER_NEUTRAL, GENDER_FEMALE_ONLY]
        is_super = True
    else:
        # Unknown gender — be safe, only GN
        applicable_genders = [GENDER_NEUTRAL]
        is_super = False

    return QuotaFilter(
        institute=institute,
        inst_type=inst_type,
        applicable_quotas=applicable_quotas,
        applicable_genders=applicable_genders,
        is_supernumerary_applicable=is_super,
    )


def compute_all_filters(
    institutes: list[str], gender: str, home_state: str
) -> dict[str, QuotaFilter]:
    """Compute filters for many institutes at once (batch optimization)."""
    return {inst: compute_filter(inst, gender, home_state) for inst in set(institutes)}
