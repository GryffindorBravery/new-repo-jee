"""Agent 5: Tier Ranker.

Assigns tier rank to institutes (0 = best) and branch rank to programs.
Used for sorting Section A output.
"""
from __future__ import annotations

from app.core.data_loader import get_bundle
from app.utils.constants import (
    INST_TYPE_GFTI,
    INST_TYPE_IIT,
    INST_TYPE_IIIT,
    INST_TYPE_NIT,
    canonical_branch,
    institute_key,
    normalize_program_name,
)


# Top-tier IIT ordering (lower = better)
OLD_IITS = [
    "Indian Institute of Technology Bombay",
    "Indian Institute of Technology Delhi",
    "Indian Institute of Technology Madras",
    "Indian Institute of Technology Kharagpur",
    "Indian Institute of Technology Kanpur",
    "Indian Institute of Technology Roorkee",
    "Indian Institute of Technology (BHU) Varanasi",
]

NEW_IITS_ORDER = [
    "Indian Institute of Technology Guwahati",
    "Indian Institute of Technology Hyderabad",
    "Indian Institute of Technology (ISM) Dhanbad",
    "Indian Institute of Technology Indore",
    "Indian Institute of Technology Ropar",
    "Indian Institute of Technology Jodhpur",
    "Indian Institute of Technology Gandhinagar",
    "Indian Institute of Technology Bhubaneswar",
    "Indian Institute of Technology Mandi",
    "Indian Institute of Technology Patna",
    "Indian Institute of Technology Tirupati",
    "Indian Institute of Technology Palakkad",
    "Indian Institute of Technology Jammu",
    "Indian Institute of Technology Goa",
    "Indian Institute of Technology Dharwad",
    "Indian Institute of Technology Bhilai",
]

# Top NITs by NIRF ranking
TOP_NITS_ORDER = [
    "National Institute of Technology, Tiruchirappalli",
    "National Institute of Technology, Warangal",
    "National Institute of Technology Karnataka, Surathkal",
    "National Institute of Technology, Rourkela",
    "National Institute of Technology Calicut",
    "Motilal Nehru National Institute of Technology Allahabad",
    "National Institute of Technology Delhi",
    "National Institute of Technology, Kurukshetra",
    "Visvesvaraya National Institute of Technology, Nagpur",
    "Malaviya National Institute of Technology Jaipur",
    "Maulana Azad National Institute of Technology Bhopal",
    "Sardar Vallabhbhai National Institute of Technology, Surat",
    "National Institute of Technology, Durgapur",
    "Dr. B R Ambedkar National Institute of Technology, Jalandhar",
]


# Punctuation-insensitive membership sets (built once).
_OLD_IIT_KEYS = {institute_key(n) for n in OLD_IITS}
_NEW_IIT_KEYS = {institute_key(n) for n in NEW_IITS_ORDER}
_TOP_NIT_KEYS = {institute_key(n) for n in TOP_NITS_ORDER}


def _institute_tier(institute: str) -> int:
    """Return numeric tier (0=best, higher=worse).

    Tier 0: Old IITs (top 7)
    Tier 1: New IITs (in canonical order)
    Tier 2: Top NITs (in NIRF-canonical order)
    Tier 3: Mid NITs / unmapped NITs
    Tier 4: IIITs (and specialised top GFTIs)
    Tier 5: GFTIs
    Tier 6: Unknown
    """
    key = institute_key(institute)
    if key in _OLD_IIT_KEYS:
        return 0
    if key in _NEW_IIT_KEYS:
        return 1
    if key in _TOP_NIT_KEYS:
        return 2

    bundle = get_bundle()
    inst_type = bundle.get_inst_type(institute)
    # Heuristic fallback for institutes absent from the curated map.
    if inst_type is None:
        n = institute.lower()
        if "national institute of technology" in n:
            inst_type = INST_TYPE_NIT
        elif "indian institute of technology" in n:
            inst_type = INST_TYPE_IIT
        elif "information technology" in n:
            inst_type = INST_TYPE_IIIT

    if inst_type == INST_TYPE_IIT:
        return 1  # unmapped IIT → treat as New IIT tier
    if inst_type == INST_TYPE_NIT:
        return 3
    if inst_type == INST_TYPE_IIIT:
        return 4
    if inst_type == INST_TYPE_GFTI:
        # Specialized schools ranked higher
        if "Indian Institute of Engineering Science and Technology" in institute:
            return 4
        if "Punjab Engineering College" in institute:
            return 4
        if "Institute of Chemical Technology" in institute:
            return 4
        return 5
    return 6


def institute_tier(institute: str) -> int:
    return _institute_tier(institute)


# Branch ordering (lower = more competitive / preferred)
BRANCH_TIER_ORDER = [
    "Computer Science and Engineering",
    "Computer Science",
    "Mathematics and Computing",
    "Artificial Intelligence and Data Science",
    "Data Science and Artificial Intelligence",
    "Artificial Intelligence and Machine Learning",
    "Artificial Intelligence",
    "Information Technology",
    "Electronics and Communication Engineering",
    "Electronics & Communication",
    "Electrical Engineering",
    "Electrical and Electronics Engineering",
    "Engineering Physics",
    "Mechanical Engineering",
    "Civil Engineering",
    "Chemical Engineering",
    "Metallurgical and Materials Engineering",
    "Architecture",
    "Bio Technology",
    "Bio Medical Engineering",
    "Aerospace Engineering",
    "Production and Industrial Engineering",
    "Mining Engineering",
    "Energy Engineering",
    "Materials Engineering",
    "Industrial Chemistry",
    "Chemistry",
    "Physics",
    "Economics",
    "Mathematics",
]


_BRANCH_TIER_INDEX = {name: i for i, name in enumerate(BRANCH_TIER_ORDER)}


def branch_tier(program: str) -> int:
    """Return numeric tier for a program (0=most competitive).

    Resolves complex/dual-degree names to a canonical branch first so that, e.g.,
    'B.Tech (Computer Science and Engineering) - MBA (...)' ranks with CSE rather
    than being dumped at the bottom.
    """
    canonical = normalize_program_name(program)
    if canonical in _BRANCH_TIER_INDEX:
        return _BRANCH_TIER_INDEX[canonical]
    resolved = canonical_branch(program)
    if resolved in _BRANCH_TIER_INDEX:
        return _BRANCH_TIER_INDEX[resolved]
    # Unknown branch — bucket at the end
    return len(BRANCH_TIER_ORDER) + 5


def combined_tier(institute: str, program: str) -> tuple[int, int]:
    """Return (institute_tier, branch_tier) tuple for sorting."""
    return (_institute_tier(institute), branch_tier(program))
