"""Crisis Mode Engine: graceful fallback when student's rank has no good options.

When a student's rank is too low for any Old IITs / Top NITs / popular IIITs,
instead of showing an empty list, this engine generates actionable fallback paths:
  1. State-level counselling (KCET, MHT-CET, WBJEE, etc.) options
  2. Top GFTIs that are still reachable
  3. Repeat-year strategy with focused prep
  4. Related branches at same tier (e.g. Engineering Physics instead of CSE)
  5. Lateral-entry / dual-degree pathways
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class CrisisAction:
    type: str  # "state_counselling", "gfti", "repeat_year", "related_branch", "lateral_entry"
    title: str
    description: str
    feasibility: str  # "high", "medium", "low"
    estimated_impact: str  # "strong", "moderate", "marginal"


# Top state-level counselling exams (outside JoSAA)
STATE_COUNSELLING_OPTIONS = [
    {
        "state": "Maharashtra",
        "exam": "MHT-CET",
        "description": "Maharashtra state counselling via MHT-CET (JEE Mains scores accepted). "
                       "Access to top Mumbai/Pune colleges like VJTI, COEP, PICT, DJ Sanghvi.",
        "link": "https://cetcell.mahacet.org/",
    },
    {
        "state": "Karnataka",
        "exam": "KCET",
        "description": "Karnataka state counselling. Access to RVCE, BMS, PES, MSRIT — "
                       "excellent placements, especially for CS/ISE/ECE.",
        "link": "https://cetonline.karnataka.gov.in/kea/",
    },
    {
        "state": "Tamil Nadu",
        "exam": "TNEA",
        "description": "Tamil Nadu Engineering Admissions. Top colleges: CEG Chennai, PSG Tech, "
                       "SSN, Thiagarajar, Velammal. Very strong for CS.",
        "link": "https://tneaonline.org/",
    },
    {
        "state": "West Bengal",
        "exam": "WBJEE",
        "description": "West Bengal Joint Entrance Examination. Access to IIEST Shibpur (tier-1), "
                       "Jadavpur University (excellent), Kalyani Government Engineering College.",
        "link": "https://wbjeeb.nic.in/",
    },
    {
        "state": "Andhra Pradesh / Telangana",
        "exam": "AP EAMCET / TS EAMCET",
        "description": "Andhra Pradesh / Telangana state counselling. Access to JNTU colleges, "
                       "Vasavi, MVSR, Chaitanya — good placements in Hyderabad IT corridor.",
        "link": "https://apeamcet.nic.in/",
    },
    {
        "state": "Uttar Pradesh",
        "exam": "UPSEE / CUET",
        "description": "Uttar Pradesh state counselling (now merged with CUET). Access to "
                       "MNNIT Allahabad (also via JoSAA), HBTU Kanpur, MMMT Gorakhpur.",
        "link": "https://upeseat.upes.ac.in/",
    },
]

# Top GFTIs that often accept higher ranks than NITs
TOP_GFTI_NOTES = [
    {
        "name": "IIEST Shibpur",
        "note": "Tier-1 GFTI — equivalent to mid-NIT. Strong alumni network in Eastern India.",
    },
    {
        "name": "Punjab Engineering College (PEC)",
        "note": "Top-tier GFTI in Chandigarh. Strong placements, especially for CSE.",
    },
    {
        "name": "ICT Mumbai (Institute of Chemical Technology)",
        "note": "Specialized institute for chemical engineering. Top placements, niche but elite.",
    },
    {
        "name": "BITS Pilani (off-campus via BITSAT)",
        "note": "Private but world-class. BITSAT exam required separately. "
                "Excellent placements, alumni network like IITs.",
    },
]


def detect_crisis(
    total_eligible_rows: int,
    safe_or_moderate_count: int,
    dream_count: int,
    jee_adv_rank: Optional[int],
    jee_mains_rank: int,
    home_state: str,
) -> bool:
    """Detect whether the student is in a 'crisis' situation.

    Crisis = fewer than 3 SAFE/MODERATE options in IITs/NITs AND no IITs available.

    Returns:
        True if crisis mode should activate.
    """
    if safe_or_moderate_count < 3:
        return True
    if jee_adv_rank is None and jee_mains_rank > 50000:
        # No JEE Adv + very high mains rank = limited options
        return True
    if total_eligible_rows < 10:
        return True
    return False


def generate_crisis_strategy(
    jee_adv_rank: Optional[int],
    jee_mains_rank: int,
    home_state: str,
    gender: str,
) -> dict:
    """Generate actionable crisis-mode strategies.

    Returns:
        Dict with crisis_status, strategies list, and overall guidance.
    """
    strategies: list[CrisisAction] = []

    # 1. State-level counselling (always recommended)
    state_info = next(
        (s for s in STATE_COUNSELLING_OPTIONS if s["state"] == home_state),
        None,
    )
    if state_info:
        strategies.append(CrisisAction(
            type="state_counselling",
            title=f"Apply via {state_info['exam']} ({state_info['state']})",
            description=state_info["description"],
            feasibility="high",
            estimated_impact="strong",
        ))
    else:
        # Add 2-3 nearby state options
        for opt in STATE_COUNSELLING_OPTIONS[:3]:
            strategies.append(CrisisAction(
                type="state_counselling",
                title=f"Apply via {opt['exam']} ({opt['state']})",
                description=opt["description"],
                feasibility="medium",
                estimated_impact="moderate",
            ))

    # 2. GFTI options
    for gfti in TOP_GFTI_NOTES[:3]:
        strategies.append(CrisisAction(
            type="gfti",
            title=f"Consider {gfti['name']}",
            description=gfti["note"],
            feasibility="high",
            estimated_impact="moderate",
        ))

    # 3. Repeat year strategy (only for high mains rank)
    if jee_mains_rank > 50000:
        strategies.append(CrisisAction(
            type="repeat_year",
            title="Consider a focused repeat year (JEE 2027)",
            description=(
                "With focused prep (1 year), students with your rank profile typically improve "
                "by 5000-15000 ranks. Dropper year is socially accepted in Indian engineering "
                "admissions and many toppers are droppers. Target: top NIT or new IITs."
            ),
            feasibility="medium",
            estimated_impact="strong",
        ))

    # 4. Related branches at same tier
    if jee_mains_rank < 50000:
        strategies.append(CrisisAction(
            type="related_branch",
            title="Consider related branches (Physics, Chemistry, Math+Computing)",
            description=(
                "Engineering Physics, Computational Physics, Math & Computing, and Applied "
                "Mathematics often have higher closing ranks than CSE. They provide strong "
                "fundamentals for AI/ML careers and research, with branch migration possible "
                "after 1st year at many IITs."
            ),
            feasibility="high",
            estimated_impact="moderate",
        ))

    # 5. Lateral entry / dual degree
    strategies.append(CrisisAction(
        type="lateral_entry",
        title="Look into Dual Degree / B.Tech + M.Tech integrated programs",
        description=(
            "Many IITs offer 5-year integrated B.Tech+M.Tech programs with slightly more "
            "relaxed cutoffs. You get the same IIT brand plus a master's degree. IIT Madras "
            "and IIT Kanpur are particularly strong for dual degrees."
        ),
        feasibility="high",
        estimated_impact="moderate",
    ))

    # 6. Female-specific: Some IITs have lower female cutoffs
    if gender == "Female":
        strategies.append(CrisisAction(
            type="female_supernumerary",
            title="Leverage Female-only (Supernumerary) seats at IITs",
            description=(
                "IITs and NITs have 20%+ supernumerary seats for women. The Female-only "
                "pool is smaller and often has significantly better closing ranks. "
                "Section B of your results should show these opportunities."
            ),
            feasibility="high",
            estimated_impact="strong",
        ))

    # Convert to dicts
    strategy_dicts = [
        {
            "type": s.type,
            "title": s.title,
            "description": s.description,
            "feasibility": s.feasibility,
            "estimated_impact": s.estimated_impact,
        }
        for s in strategies
    ]

    # Overall guidance
    rank_context = []
    if jee_adv_rank:
        rank_context.append(f"JEE Advanced rank {jee_adv_rank}")
    rank_context.append(f"JEE Mains rank {jee_mains_rank}")

    overall = (
        f"Your profile ({', '.join(rank_context)}, {home_state}, {gender}) has limited "
        "options in the standard JoSAA counselling. The strategies below — starting with "
        "state-level counselling and GFTI options — typically yield 2-3 strong admits "
        "even in challenging rank ranges. A repeat year is also a valid, respected path "
        "if you can commit to focused preparation."
    )

    return {
        "crisis_status": True,
        "rank_summary": {
            "jee_adv_rank": jee_adv_rank,
            "jee_mains_rank": jee_mains_rank,
            "home_state": home_state,
            "gender": gender,
        },
        "strategies": strategy_dicts,
        "overall_guidance": overall,
        "disclaimer": (
            "This is a fallback strategy based on patterns from previous years. "
            "Always verify with JoSAA Business Rules and consult a qualified counsellor "
            "for decisions worth lakhs of rupees."
        ),
    }
