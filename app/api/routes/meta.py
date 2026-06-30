"""Meta endpoints: /institutes, /programs, /states."""
from __future__ import annotations

from fastapi import APIRouter, Query

from app.api.schemas import (
    InstituteInfo,
    InstitutesResponse,
    ProgramInfo,
    ProgramsResponse,
    StatesResponse,
)
from app.core.data_loader import get_bundle
from app.core.institute_classifier import classify
from app.core.state_mapper import get_state
from app.utils.constants import INDIAN_STATES, normalize_program_name

router = APIRouter()


@router.get("/states", response_model=StatesResponse)
def list_states() -> StatesResponse:
    """Return the Indian states and union territories used for home-state routing."""
    return StatesResponse(states=INDIAN_STATES)


@router.get("/institutes", response_model=InstitutesResponse)
def list_institutes(
    type: str | None = Query(default=None, description="Filter by type: IIT, NIT, IIIT, GFTI_OTHER"),
    state: str | None = Query(default=None, description="Filter by state name"),
) -> InstitutesResponse:
    """Return list of institutes, optionally filtered by type and/or state."""
    bundle = get_bundle()

    # Collect unique institutes from cutoff rows
    seen: dict[str, InstituteInfo] = {}
    for row in bundle.cutoffs:
        if row.institute in seen:
            continue
        # Find type (punctuation-insensitive, with classifier fallback)
        inst_type = bundle.get_inst_type(row.institute) or classify(row.institute)
        if type and inst_type != type:
            continue
        inst_state = get_state(row.institute)
        if state and inst_state != state:
            continue
        nirf_rank = (bundle.get_nirf(row.institute) or {}).get("nirf_rank")
        seen[row.institute] = InstituteInfo(
            name=row.institute,
            type=inst_type or "UNKNOWN",
            state=inst_state,
            nirf_rank=nirf_rank,
        )

    return InstitutesResponse(institutes=list(seen.values()))


@router.get("/programs", response_model=ProgramsResponse)
def list_programs() -> ProgramsResponse:
    """Return all unique programs (canonical form)."""
    bundle = get_bundle()
    canonical_set = set()
    for row in bundle.cutoffs:
        canonical_set.add(normalize_program_name(row.program))
    return ProgramsResponse(
        programs=[
            ProgramInfo(name=c, canonical=c) for c in sorted(canonical_set)
        ]
    )
