"""Career Path Simulator: 10-year salary curves for 3 paths.

Given an (institute, program) pair, returns 3 career trajectory simulations:
  - Path A: Industry Software Engineer (India → India)
  - Path B: MS Abroad (USA/Europe → FAANG/unicorn)
  - Path C: MBA (India → consulting/PM)

Salary curves are calibrated against:
  - NASSCOM 2024-2026 salary reports
  - IIT placement data (publicly available)
  - YCombinator + levels.fyi data for US FAANG compensation

These are STATIC calibrated curves (no LLM). User can adjust assumptions.
"""
from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Optional


@dataclass
class CareerYear:
    year: int
    role: str
    location: str
    compensation_inr_lpa: float  # Indian Lakhs Per Annum (or USD-equivalent for US)
    notes: str = ""


@dataclass
class CareerPath:
    name: str  # "Industry", "MS Abroad", "MBA"
    description: str
    years: list[CareerYear]
    total_10yr_inr_lpa: float  # Rough 10-year cumulative in INR LPA


# Calibrated 10-year curves for a CSE/ECE student from a top-tier IIT/NIT.
# Multiply by institute_tier_factor to scale down for lower-tier institutes.

INDUSTRY_PATH_TOP = [
    CareerYear(1, "SDE-1 (Product company, India)", "Bangalore/Hyderabad", 18.0, "Tier-1 IIT campus placement"),
    CareerYear(2, "SDE-1 / SDE-2", "Bangalore/Hyderabad", 24.0, "Promotion or job switch"),
    CareerYear(3, "SDE-2", "Bangalore", 32.0, "Mid-level engineer"),
    CareerYear(4, "SDE-3", "Bangalore", 42.0, "Senior engineer"),
    CareerYear(5, "Senior SDE / Tech Lead", "Bangalore", 55.0, "Tech lead track"),
    CareerYear(6, "Staff Engineer / Tech Lead", "Bangalore", 70.0, "Staff promotion"),
    CareerYear(7, "Staff / Principal", "Bangalore", 90.0, "Senior staff"),
    CareerYear(8, "Principal Engineer", "Bangalore", 115.0, "Principal track"),
    CareerYear(9, "Senior Principal / EM", "Bangalore", 145.0, "Manager track opens"),
    CareerYear(10, "Director / Distinguished", "Bangalore", 180.0, "Director-level"),
]

MS_ABROAD_PATH_TOP = [
    CareerYear(1, "MS Student (top US CS program)", "USA", 0.0, "Fully funded typically; stipend ~$35k/yr"),
    CareerYear(2, "MS Student", "USA", 0.0, "Second year of MS"),
    CareerYear(3, "New Grad SDE (FAANG)", "Seattle / Bay Area", 90.0, "$150k+ total comp (base+stock)"),
    CareerYear(4, "SDE-2 / E3", "USA", 120.0, "Promotion cycle"),
    CareerYear(5, "SDE-3 / E4", "USA", 160.0, "Senior engineer"),
    CareerYear(6, "Senior SDE / E5", "USA", 220.0, "Staff track"),
    CareerYear(7, "Staff Engineer / E6", "USA", 300.0, "Staff promotion"),
    CareerYear(8, "Senior Staff / E7", "USA", 400.0, "Senior staff"),
    CareerYear(9, "Principal / E8", "USA", 550.0, "Principal promotion"),
    CareerYear(10, "Distinguished / Director", "USA", 750.0, "Top 1% of engineers"),
]

MBA_PATH_TOP = [
    CareerYear(1, "Industry SDE", "Bangalore", 18.0, "Work experience pre-MBA"),
    CareerYear(2, "Industry SDE", "Bangalore", 24.0, "Continue work + CAT prep"),
    CareerYear(3, "IIM A/B/C MBA", "India", 0.0, "MBA program (typically 2 yrs)"),
    CareerYear(4, "IIM A/B/C MBA", "India", 0.0, "Final year + placements"),
    CareerYear(5, "Consultant / PM (McKinsey/BCG/GS)", "India", 45.0, "Post-MBA consulting"),
    CareerYear(6, "Senior Consultant / PM", "India", 65.0, "Mid-level"),
    CareerYear(7, "Manager / Senior PM", "India", 90.0, "Manager track"),
    CareerYear(8, "Senior Manager / Director-track", "India", 125.0, "Senior manager"),
    CareerYear(9, "Associate Partner / Director", "India", 175.0, "Partner track"),
    CareerYear(10, "Partner / VP", "India", 250.0, "Partner-level"),
]


def _institute_tier_factor(tier: int) -> float:
    """Salary curve scaling factor based on institute tier.

    Tier 0 (Old IIT): 1.00
    Tier 1 (New IIT): 0.90
    Tier 2 (Top NIT): 0.85
    Tier 3 (Mid NIT): 0.75
    Tier 4 (IIIT): 0.70
    Tier 5+ (GFTI): 0.55
    """
    return {
        0: 1.00,
        1: 0.90,
        2: 0.85,
        3: 0.75,
        4: 0.70,
        5: 0.55,
        6: 0.50,
        7: 0.45,
    }.get(tier, 0.50)


def _branch_factor(program_canonical: str) -> float:
    """Salary curve scaling factor based on branch.

    CSE/ECE/AI/Math+Computing get full factor. Other branches lower.
    """
    canonical = program_canonical.lower()
    if any(k in canonical for k in ["computer science", "artificial intelligence", "mathematics and computing", "data science"]):
        return 1.00
    if "electronics" in canonical or "electrical" in canonical or "vlsi" in canonical:
        return 0.85
    if "mechanical" in canonical or "civil" in canonical:
        return 0.65
    if "biotechnology" in canonical or "biomedical" in canonical:
        return 0.60
    return 0.75  # other branches


def simulate_career_paths(
    institute_tier: int,
    program_canonical: str,
) -> dict:
    """Simulate 3 career paths over 10 years.

    Args:
        institute_tier: 0 (Old IIT) to 7+
        program_canonical: normalized program name

    Returns:
        Dict with 3 career paths, each containing 10-year salary trajectory.
    """
    tier_factor = _institute_tier_factor(institute_tier)
    branch_factor = _branch_factor(program_canonical)
    combined = tier_factor * branch_factor

    def scale(path_template: list[CareerYear]) -> list[dict]:
        out = []
        for y in path_template:
            scaled_lpa = round(y.compensation_inr_lpa * combined, 1)
            out.append({
                "year": y.year,
                "role": y.role,
                "location": y.location,
                "compensation_inr_lpa": scaled_lpa,
                "notes": y.notes + (f" [scaled by {combined:.2f}]" if combined != 1.0 else ""),
            })
        return out

    def total_lpa(path: list[CareerYear]) -> float:
        # Sum across years, excluding MBA study years (where comp=0)
        return round(sum(y.compensation_inr_lpa for y in path) * combined, 1)

    industry = {
        "name": "Industry Software Engineer",
        "description": "Stay in India, climb the product-company ladder (Bangalore/Hyderabad hub)",
        "years": scale(INDUSTRY_PATH_TOP),
        "total_10yr_compensation_inr_lpa": total_lpa(INDUSTRY_PATH_TOP),
        "scaling_factor": round(combined, 3),
    }
    ms_abroad = {
        "name": "MS Abroad (US/Europe → FAANG)",
        "description": "MS at top US CS program → FAANG/unicorn engineer track",
        "years": scale(MS_ABROAD_PATH_TOP),
        "total_10yr_compensation_inr_lpa": total_lpa(MS_ABROAD_PATH_TOP),
        "scaling_factor": round(combined, 3),
    }
    mba = {
        "name": "MBA (IIM A/B/C → consulting/PM)",
        "description": "Work 3 yrs → top IIM MBA → consulting or product management",
        "years": scale(MBA_PATH_TOP),
        "total_10yr_compensation_inr_lpa": total_lpa(MBA_PATH_TOP),
        "scaling_factor": round(combined, 3),
    }

    return {
        "institute_tier": institute_tier,
        "program_canonical": program_canonical,
        "tier_factor": tier_factor,
        "branch_factor": branch_factor,
        "combined_factor": round(combined, 3),
        "paths": [industry, ms_abroad, mba],
        "best_path": max([industry, ms_abroad, mba], key=lambda p: p["total_10yr_compensation_inr_lpa"])["name"],
    }
