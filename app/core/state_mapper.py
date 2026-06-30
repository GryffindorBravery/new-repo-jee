"""Agent 4: State Mapper.

Maps institute name → Indian state. Critical for HS/OS quota routing.
"""
from __future__ import annotations

from app.core.data_loader import get_bundle
from app.utils.constants import normalize_institute_name


def get_state(institute_name: str) -> str | None:
    """Return the home state of an institute, or None if unknown."""
    if not institute_name:
        return None
    return get_bundle().get_state(institute_name)


def is_home_state(institute_name: str, student_state: str) -> bool:
    """True if student_state matches the institute's home state.

    JoSAA defines 'Home State' as the state where the student appeared
    for Class 12 board exam — NOT domicile or birthplace.
    """
    if not student_state or not institute_name:
        return False
    inst_state = get_state(institute_name)
    if not inst_state:
        return False
    return _states_match(inst_state, student_state)


def _states_match(a: str, b: str) -> bool:
    """Fuzzy state match handling common variants."""
    if not a or not b:
        return False
    a_low = a.strip().lower()
    b_low = b.strip().lower()
    if a_low == b_low:
        return True
    # Common aliases
    aliases = {
        "jammu and kashmir": {"jammu & kashmir", "jammu and kashmir", "jk", "j&k"},
        "orissa": {"odisha", "orissa"},
        "pondicherry": {"puducherry", "pondicherry"},
    }
    for canonical, variants in aliases.items():
        if a_low in variants and b_low in variants:
            return True
    return False
