"""Constants used across the application."""

# All Indian states and union territories
INDIAN_STATES = [
    "Andhra Pradesh",
    "Arunachal Pradesh",
    "Assam",
    "Bihar",
    "Chhattisgarh",
    "Delhi",
    "Goa",
    "Gujarat",
    "Haryana",
    "Himachal Pradesh",
    "Jammu and Kashmir",
    "Jharkhand",
    "Karnataka",
    "Kerala",
    "Ladakh",
    "Madhya Pradesh",
    "Maharashtra",
    "Manipur",
    "Meghalaya",
    "Mizoram",
    "Nagaland",
    "Odisha",
    "Puducherry",
    "Punjab",
    "Rajasthan",
    "Sikkim",
    "Tamil Nadu",
    "Telangana",
    "Tripura",
    "Uttarakhand",
    "Uttar Pradesh",
    "West Bengal",
    "Chandigarh",
]

# Quota identifiers (as they appear in the dataset)
QUOTAS = ["AI", "HS", "OS", "JK", "LA", "GO"]

# Gender identifiers (as they appear in the dataset)
GENDER_NEUTRAL = "Gender-Neutral"
GENDER_FEMALE_ONLY = "Female-only (including Supernumerary)"

# Institute types
INST_TYPE_IIT = "IIT"
INST_TYPE_NIT = "NIT"
INST_TYPE_IIIT = "IIIT"
INST_TYPE_GFTI = "GFTI_OTHER"

# Band classifications
BAND_DREAM = "DREAM"
BAND_SAFE = "SAFE"
BAND_MODERATE = "MODERATE"
BAND_REACH = "REACH"
BAND_OUT = "OUT"
BAND_SUPPRESSED_DREAM = "SUPPRESSED_DREAM"  # Too safe, hidden by default
BAND_SUPPRESSED_OUT = "SUPPRESSED_OUT"  # Too hard, hidden by default

# Interest clusters (matches branch_interest_matrix.json keys)
INTEREST_CLUSTERS = [
    "tech_builder", "ai_research", "product_builder", "data", "infra",
    "security", "researcher", "leader", "maker", "semiconductor",
    "robotics", "energy", "aerospace", "biomedical", "green_tech",
    "core_engineering", "entrepreneur", "explorer",
]


def normalize_program_name(name: str) -> str:
    """Strip degree suffix to canonical program name for matching.

    Example: 'Computer Science and Engineering (4 Years, Bachelor of Technology)'
          -> 'Computer Science and Engineering'
    """
    import re
    if not name:
        return ""
    # Strip "(...)" suffix and surrounding whitespace
    return re.sub(r"\s*\([^)]*\)\s*$", "", str(name)).strip()


def normalize_institute_name(name: str) -> str:
    """Normalize institute name by collapsing whitespace."""
    if not name:
        return ""
    import re
    return re.sub(r"\s+", " ", str(name)).strip()


def institute_key(name: str) -> str:
    """Punctuation-insensitive matching key for institute names.

    The dataset and the curated JSONs disagree on commas/periods for a few
    institutes (e.g. 'National Institute of Technology Durgapur' vs
    '... Technology, Durgapur'). Matching on this key makes every lookup
    (state, NIRF, tier, type) robust to that drift.
    """
    if not name:
        return ""
    import re
    n = normalize_institute_name(name).lower()
    n = n.replace(".", " ").replace(",", " ").replace("&", " and ")
    n = re.sub(r"\s+", " ", n).strip()
    return n


def normalize_program_lookup(name: str) -> str:
    """Aggressive normalization for branch_interest_matrix lookup.

    Handles common aliases:
      'CSE' -> 'Computer Science and Engineering'
      'CS'  -> 'Computer Science and Engineering'
      'ECE' -> 'Electronics and Communication Engineering'
    """
    canonical = normalize_program_name(name)
    aliases = {
        "CSE": "Computer Science and Engineering",
        "CS": "Computer Science and Engineering",
        "Computer Science": "Computer Science and Engineering",
        "Comp Sci": "Computer Science and Engineering",
        "Computer Sc.": "Computer Science and Engineering",
        "ECE": "Electronics and Communication Engineering",
        "EC": "Electronics and Communication Engineering",
        "E&CE": "Electronics and Communication Engineering",
        "EE": "Electrical Engineering",
        "EEE": "Electrical and Electronics Engineering",
        "Mech": "Mechanical Engineering",
        "ME": "Mechanical Engineering",
        "Civil": "Civil Engineering",
        "CE": "Civil Engineering",
        "Chem": "Chemical Engineering",
        "Mett": "Metallurgical and Materials Engineering",
        "MetE": "Metallurgical and Materials Engineering",
        "AI": "Artificial Intelligence",
        "AI&DS": "Artificial Intelligence and Data Science",
        "AIDS": "Artificial Intelligence and Data Science",
        "DS&AI": "Data Science and Artificial Intelligence",
        "AI&ML": "Artificial Intelligence and Machine Learning",
        "AIML": "Artificial Intelligence and Machine Learning",
        "IT": "Information Technology",
        "Math & Computing": "Mathematics and Computing",
        "MnC": "Mathematics and Computing",
        "EP": "Engineering Physics",
        "BioTech": "Bio Technology",
        "BT": "Bio Technology",
        "Biotech": "Bio Technology",
        "BME": "Bio Medical Engineering",
        "BM": "Bio Medical Engineering",
        "Aerospace": "Aerospace Engineering",
        "AE": "Aerospace Engineering",
        "Arch": "Architecture",
    }
    return aliases.get(canonical, canonical)


# Keyword → canonical matrix branch. Order matters: most specific first.
# Used to map the dataset's 243 raw program names (dual degrees, MBA combos,
# specialisations, "Abu Dhabi Campus - ...", etc.) onto the ~32 branches that
# the interest / trend / flexibility matrices actually score.
_BRANCH_KEYWORD_RULES = [
    (r"micro ?electronic|vlsi", "Electronics and Communication Engineering"),
    (r"artificial intelligence and machine learning|ai and ml|ai&ml|\baiml\b|machine learning",
     "Artificial Intelligence and Machine Learning"),
    (r"data science and artificial intelligence", "Data Science and Artificial Intelligence"),
    (r"artificial intelligence and data|ai and data science|ai & data", "Artificial Intelligence and Data Science"),
    (r"artificial intelligen|\bai\b", "Artificial Intelligence"),
    (r"mathematics and computing|maths and computing|math.*comput", "Mathematics and Computing"),
    (r"statistics and data|computational and data|data science|data engineering|data analyt",
     "Data Science and Artificial Intelligence"),
    (r"information technology|internet of things|\biot\b", "Information Technology"),
    (r"computer science|computing|\bcse\b|computer engineering|computer and|\bcomputer\b",
     "Computer Science and Engineering"),
    (r"electronics and instrumentation|instrumentation", "Electronics and Instrumentation Engineering"),
    (r"electronics and communication|electronics & communication|\bece\b", "Electronics and Communication Engineering"),
    (r"electrical and electronics|\beee\b", "Electrical and Electronics Engineering"),
    (r"electrical", "Electrical Engineering"),
    (r"electronic", "Electronics and Communication Engineering"),
    (r"engineering physics", "Engineering Physics"),
    (r"computational mechanics|computational engineering", "Engineering and Computational Mechanics"),
    (r"robotic|automation|mechatronic", "Mechanical Engineering"),
    (r"mechanical", "Mechanical Engineering"),
    (r"aerospace|aeronautic|avionic|aviation|space science", "Aerospace Engineering"),
    (r"civil|structural|geotech|environmental|transportation", "Civil Engineering"),
    (r"chemical|pharmaceutic|dairy|agricultur|\bfood\b", "Chemical Engineering"),
    (r"metallurg", "Metallurgical and Materials Engineering"),
    (r"materials? (science|engineer)|ceramic|textile|carpet|printing|packaging|fashion|apparel",
     "Materials Science and Engineering"),
    (r"bio ?medical|biomedical", "Bio Medical Engineering"),
    (r"biotech|bio tech|biochemical|bio ?engineer|biological|bioscience|life science",
     "Bio Technology"),
    (r"mining", "Mining Engineering"),
    (r"energy", "Energy Engineering"),
    (r"production|industrial (engineer|and systems)|manufacturing", "Production and Industrial Engineering"),
    (r"architecture|\bplanning\b|\bdesign\b", "Architecture"),
    (r"economics", "Economics"),
    (r"industrial chem", "Industrial Chemistry"),
    (r"chemistry|chemical sci", "Chemistry"),
    (r"\bphysics\b|physical science", "Physics"),
    (r"mathematics|\bmaths\b|statistic", "Mathematics and Computing"),
    (r"geolog|geophysic|earth|petroleum|ocean", "Engineering Physics"),
]


def canonical_branch(name: str) -> str:
    """Resolve a raw program name to a canonical matrix branch.

    Tries the alias map / exact canonical first, then keyword rules. Falls back
    to the parenthetical-stripped name when nothing matches (rare niche programs
    like 'Animation and VFX' — these score neutrally rather than crashing).
    """
    if not name:
        return ""
    import re
    canonical = normalize_program_lookup(name)
    # Exact alias/canonical hits are already matrix-aligned for the common cases.
    lowered = str(name).lower()
    for pattern, target in _BRANCH_KEYWORD_RULES:
        if re.search(pattern, lowered):
            return target
    return canonical
