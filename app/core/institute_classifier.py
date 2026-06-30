"""Agent 1: Institute Classifier.

Classifies an institute into IIT/NIT/IIIT/GFTI based on name.
"""
from __future__ import annotations

from app.core.data_loader import get_bundle
from app.utils.constants import (
    INST_TYPE_GFTI,
    INST_TYPE_IIT,
    INST_TYPE_IIIT,
    INST_TYPE_NIT,
    normalize_institute_name,
)


def classify(institute_name: str) -> str:
    """Return institute type: 'IIT', 'NIT', 'IIIT', or 'GFTI_OTHER'.

    Looks up in state_institute_map which is the canonical source of truth.
    Returns 'UNKNOWN' if not found (shouldn't happen for valid 2025 data).
    """
    if not institute_name:
        return "UNKNOWN"

    norm = normalize_institute_name(institute_name)
    bundle = get_bundle()

    # Curated map is the source of truth (punctuation-insensitive lookup).
    mapped = bundle.get_inst_type(norm)
    if mapped:
        return mapped

    # Fallback: heuristic by name
    n = norm.lower()
    if "indian institute of technology" in n or n.startswith("iit "):
        return INST_TYPE_IIT
    if "national institute of technology" in n or n.startswith("nit "):
        return INST_TYPE_NIT
    if "indian institute of information technology" in n or n.startswith("iiit "):
        return INST_TYPE_IIIT
    return INST_TYPE_GFTI


def is_iit(name: str) -> bool:
    return classify(name) == INST_TYPE_IIT


def is_nit(name: str) -> bool:
    return classify(name) == INST_TYPE_NIT


def is_iiit(name: str) -> bool:
    return classify(name) == INST_TYPE_IIIT
