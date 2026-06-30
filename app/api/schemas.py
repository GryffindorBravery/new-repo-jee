"""Pydantic request/response schemas for the API."""
from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


# ----- Request models -----

class PredictRequest(BaseModel):
    """Input to /predict endpoint."""

    jee_adv_rank: Optional[int] = Field(
        default=None,
        ge=1,
        le=2_000_000,
        description="JEE Advanced rank (optional). Required for IIT options.",
    )
    jee_mains_rank: int = Field(
        ...,
        ge=1,
        le=2_000_000,
        description="JEE Mains rank. Required for NIT/IIIT/GFTI options.",
    )
    gender: Literal["Male", "Female"] = Field(
        ...,
        description="Student gender (affects supernumerary seat eligibility).",
    )
    home_state: str = Field(
        ...,
        min_length=1,
        description="State where student appeared for Class 12 board exam.",
    )
    interests: list[str] | dict[str, float] = Field(
        default_factory=list,
        description="Interest cluster weights. Can be list of cluster ids (uniform weight) "
                    "or dict {cluster_id: weight} from questionnaire.",
    )
    tolerance_buffer: int = Field(
        default=8000,
        ge=0,
        le=50_000,
        description="Rank gap above which 'too safe' options are suppressed.",
    )
    reach_buffer: int = Field(
        default=-2000,
        ge=-50_000,
        le=0,
        description="Negative rank gap below which 'too hard' options are suppressed.",
    )
    limit: int = Field(
        default=50,
        ge=1,
        le=500,
        description="Max results to return per section.",
    )
    include_suppressed: bool = Field(
        default=False,
        description="If true, include suppressed (too-safe / too-hard) rows.",
    )

    @field_validator("home_state")
    @classmethod
    def normalize_state(cls, v: str) -> str:
        return v.strip().title()


# ----- Response models -----

class SectionARow(BaseModel):
    """One eligibility row in Section A output."""

    institute: str
    institute_tier: int
    institute_state: Optional[str]
    program: str
    program_canonical: str
    branch_tier: int
    quota: str
    gender: str
    opening_rank: int
    closing_rank: int
    rank_used: int
    rank_gap: int
    band: str
    admission_probability: float
    is_supernumerary: bool
    is_suppressed: bool


class PredictResponse(BaseModel):
    """Output of /predict endpoint."""

    status: str = "success"
    input_summary: dict
    section_a: list[SectionARow]
    section_b: list[dict] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    meta: dict = Field(default_factory=dict)
    explanations: Optional[dict] = Field(
        default=None,
        description="LLM-generated explanations for Section B (interest_match entries). "
                    "Contains: recommendation_explanations (dict rank → text), "
                    "cross_comparison (text), overall_guidance (text), "
                    "_source ('groq' | 'template' | 'cache').",
    )


class HealthResponse(BaseModel):
    """Output of /health endpoint."""

    status: str
    data_loaded: bool
    cutoff_rows: int
    nirf_institutes: int
    version: str = "0.1.0"


class InstituteInfo(BaseModel):
    """One institute in /meta/institutes response."""

    name: str
    type: str
    state: Optional[str]
    nirf_rank: Optional[int] = None


class ProgramInfo(BaseModel):
    """One program in /meta/programs response."""

    name: str
    canonical: str


class StatesResponse(BaseModel):
    states: list[str]


class InstitutesResponse(BaseModel):
    institutes: list[InstituteInfo]


class ProgramsResponse(BaseModel):
    programs: list[ProgramInfo]
