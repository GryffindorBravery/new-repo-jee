"""Data loader for Excel cutoffs + JSON lookups. Loads once at app startup."""
from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import pandas as pd

from app.config import settings
from app.utils.constants import (
    institute_key,
    normalize_institute_name,
    normalize_program_name,
)

logger = logging.getLogger(__name__)


@dataclass
class CutoffRow:
    """Single normalized cutoff entry."""

    institute: str
    program: str
    program_canonical: str  # normalized for matching
    quota: str
    seat_type: str
    gender: str
    opening_rank: int
    closing_rank: int

    def is_supernumerary_female(self) -> bool:
        return "Female-only" in self.gender

    def is_gender_neutral(self) -> bool:
        return self.gender == "Gender-Neutral"


@dataclass
class DataBundle:
    """All data loaded at startup. Single source of truth."""

    cutoffs: list[CutoffRow] = field(default_factory=list)
    cutoffs_df: pd.DataFrame = field(default_factory=pd.DataFrame)
    state_map: dict[str, dict[str, str]] = field(default_factory=dict)
    nirf: dict[str, dict[str, Any]] = field(default_factory=dict)
    quota_policies: dict[str, dict[str, Any]] = field(default_factory=dict)
    branch_interest: dict[str, dict[str, float]] = field(default_factory=dict)
    branch_flexibility: dict[str, int] = field(default_factory=dict)
    trend_signals: dict[str, dict[str, Any]] = field(default_factory=dict)

    # Indexes (all keyed by punctuation-insensitive institute_key)
    _institute_to_state: dict[str, str] = field(default_factory=dict)
    _inst_type_by_key: dict[str, str] = field(default_factory=dict)
    _nirf_by_key: dict[str, dict[str, Any]] = field(default_factory=dict)
    _quota_by_inst: dict[str, set[str]] = field(default_factory=dict)
    _inst_type_index: dict[str, list[CutoffRow]] = field(default_factory=dict)

    def get_state(self, institute_name: str) -> str | None:
        return self._institute_to_state.get(institute_key(institute_name))

    def get_inst_type(self, institute_name: str) -> str | None:
        """Get institute type (IIT/NIT/IIIT/GFTI_OTHER) from the curated map.

        Punctuation-insensitive; returns None if not present in state_map.
        """
        return self._inst_type_by_key.get(institute_key(institute_name))

    def get_nirf(self, institute_name: str) -> dict[str, Any] | None:
        """Return the NIRF metadata dict for an institute, or None."""
        return self._nirf_by_key.get(institute_key(institute_name))

    def get_quota_set(self, institute_name: str) -> set[str]:
        """Return the set of quota codes that appear for this institute in the data.

        Keyed by punctuation-insensitive institute_key so callers can pass the
        comma-free form (e.g. 'NIT Srinagar') and still match the dataset's
        'National Institute of Technology, Srinagar'.
        """
        return self._quota_by_inst.get(institute_key(institute_name), set())

    def rows_for_institute(self, institute_name: str) -> list[CutoffRow]:
        norm = normalize_institute_name(institute_name)
        return [r for r in self.cutoffs if r.institute == norm]


@lru_cache(maxsize=1)
def load_data() -> DataBundle:
    """Load all data once and cache. Returns DataBundle singleton."""
    logger.info("Loading data bundle...")
    bundle = DataBundle()

    # 1. Load Excel cutoffs
    bundle.cutoffs_df = _load_cutoffs_df(settings.cutoffs_xlsx)
    bundle.cutoffs = _cutoffs_df_to_rows(bundle.cutoffs_df)
    logger.info(f"Loaded {len(bundle.cutoffs)} cutoff rows from Excel")

    # 2. Load JSON lookups
    bundle.state_map = _load_json(settings.state_map_json)
    bundle.nirf = _load_json(settings.nirf_json).get("institutes", {})
    bundle.quota_policies = _load_json(settings.quota_policies_json)
    bi = _load_json(settings.branch_interest_json)
    bundle.branch_interest = bi.get("branch_scores", {})
    bundle.branch_flexibility = bi.get("flexibility_scores", {})
    bundle.trend_signals = _load_json(settings.trend_signals_json).get("signals", {})

    # 3. Build indexes (punctuation-insensitive where institute names are involved)
    bundle._institute_to_state = _build_state_index(bundle.state_map)
    bundle._inst_type_by_key = _build_inst_type_by_key(bundle.state_map)
    bundle._nirf_by_key = {institute_key(name): meta for name, meta in bundle.nirf.items()}
    bundle._quota_by_inst = _build_quota_index(bundle.cutoffs)
    bundle._inst_type_index = _build_inst_type_index(bundle.cutoffs)

    logger.info(
        f"DataBundle loaded: {len(bundle.cutoffs)} rows, "
        f"{len(bundle.nirf)} NIRF institutes, "
        f"{len(bundle.branch_interest)} branch scores"
    )
    return bundle


def reload_data() -> DataBundle:
    """Force reload (used by tests and admin endpoints)."""
    load_data.cache_clear()
    return load_data()


def _load_cutoffs_df(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"Cutoffs Excel not found at {path}")
    df = pd.read_excel(path)
    # Normalize column names (some Excel files have spaces)
    df.columns = [c.strip() for c in df.columns]
    # Coerce rank columns to int (handle any stray strings/NaN)
    df["Opening Rank"] = pd.to_numeric(df["Opening Rank"], errors="coerce").fillna(0).astype(int)
    df["Closing Rank"] = pd.to_numeric(df["Closing Rank"], errors="coerce").fillna(0).astype(int)
    # Normalize string columns
    for col in ["Institute", "Academic Program Name", "Quota", "Seat Type", "Gender"]:
        df[col] = df[col].astype(str).str.strip()
    return df


def _cutoffs_df_to_rows(df: pd.DataFrame) -> list[CutoffRow]:
    rows: list[CutoffRow] = []
    for _, r in df.iterrows():
        institute = normalize_institute_name(r["Institute"])
        program = str(r["Academic Program Name"]).strip()
        rows.append(
            CutoffRow(
                institute=institute,
                program=program,
                program_canonical=normalize_program_name(program),
                quota=str(r["Quota"]).strip(),
                seat_type=str(r["Seat Type"]).strip(),
                gender=str(r["Gender"]).strip(),
                opening_rank=int(r["Opening Rank"]),
                closing_rank=int(r["Closing Rank"]),
            )
        )
    return rows


def _load_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        logger.warning(f"JSON file not found at {path}, returning empty dict")
        return {}
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _build_state_index(state_map: dict) -> dict[str, str]:
    """Flat index: institute_key -> state.

    Keyed by punctuation-insensitive institute_key so dataset/JSON comma drift
    (e.g. 'NIT Durgapur' vs 'NIT, Durgapur') still resolves. Skips non-dict
    metadata entries ('version', 'description').
    """
    idx: dict[str, str] = {}
    for type_key, mapping in state_map.items():
        if not isinstance(mapping, dict):
            continue
        for inst, state in mapping.items():
            idx[institute_key(inst)] = state
    return idx


def _build_inst_type_by_key(state_map: dict) -> dict[str, str]:
    """Flat index: institute_key -> type (IIT/NIT/IIIT/GFTI_OTHER)."""
    idx: dict[str, str] = {}
    for type_key, mapping in state_map.items():
        if not isinstance(mapping, dict):
            continue
        for inst in mapping:
            idx[institute_key(inst)] = type_key
    return idx


def _build_quota_index(rows: list[CutoffRow]) -> dict[str, set[str]]:
    """Index: institute_key -> set of quota codes present in the data."""
    idx: dict[str, set[str]] = {}
    for r in rows:
        idx.setdefault(institute_key(r.institute), set()).add(r.quota)
    return idx


def _build_inst_type_index(rows: list[CutoffRow]) -> dict[str, list[CutoffRow]]:
    idx: dict[str, list[CutoffRow]] = {}
    for r in rows:
        idx.setdefault(r.institute, []).append(r)
    return idx


def get_bundle() -> DataBundle:
    """Public accessor for the singleton DataBundle."""
    return load_data()
