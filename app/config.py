"""Application configuration — loaded from .env or environment variables."""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All settings are backed by env vars (or .env at project root).

    Precedence: environment variable > .env file > field default.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    # ── Paths ─────────────────────────────────────────────────────────────
    project_root: Path = Path(__file__).resolve().parent.parent
    data_dir: Path = Path(__file__).resolve().parent.parent / "data"
    cutoffs_xlsx: Path = Path(__file__).resolve().parent.parent / "data" / "JEE_2025_Cutoffs.xlsx"
    state_map_json: Path = Path(__file__).resolve().parent.parent / "data" / "state_institute_map.json"
    nirf_json: Path = Path(__file__).resolve().parent.parent / "data" / "nirf_data.json"
    quota_policies_json: Path = Path(__file__).resolve().parent.parent / "data" / "quota_policies.json"
    branch_interest_json: Path = Path(__file__).resolve().parent.parent / "data" / "branch_interest_matrix.json"
    trend_signals_json: Path = Path(__file__).resolve().parent.parent / "data" / "trend_signals.json"
    questions_yaml: Path = Path(__file__).resolve().parent.parent / "data" / "questions.yaml"

    # ── Groq LLM ──────────────────────────────────────────────────────────
    enable_llm: bool = True
    groq_api_key: str = ""
    groq_fast_model: str = "meta-llama/llama-4-scout-17b-16e-instruct"
    groq_quality_model: str = "llama-3.3-70b-versatile"
    groq_max_retries: int = 2
    groq_timeout_seconds: float = 12.0

    # Groq free-tier rate limits (sliding-window)
    groq_rpm_limit: int = 25
    groq_tpm_limit: int = 5000
    groq_rpd_limit: int = 12000

    # ── Web Search Agent ───────────────────────────────────────────────────
    # Set ENABLE_WEB_SEARCH=true to enrich recommendations with live data
    enable_web_search: bool = False
    web_search_max_results: int = 3          # snippets per query
    web_search_enrich_top_n: int = 5         # how many section-B candidates to enrich

    # Set VERIFY_DATA_WITH_SEARCH=true to cross-check CSV/XLSX cutoffs
    # against JoSAA search results before surfacing them. Slower but more accurate.
    verify_data_with_search: bool = False

    # ── Server ────────────────────────────────────────────────────────────
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    log_level: str = "INFO"
    cors_origins: list[str] = ["*"]

    # ── Cache ─────────────────────────────────────────────────────────────
    cache_ttl_hours: int = 24
    session_ttl_hours: int = 2
    enable_redis: bool = False
    redis_url: str = "redis://localhost:6379"

    # ── Scoring weights (composite = sum of weight_i × score_i) ───────────
    weight_interest: float = 0.35
    weight_rank_fit: float = 0.25
    weight_trend: float = 0.20
    weight_quality: float = 0.15
    weight_geo: float = 0.05

    # ── Questionnaire ─────────────────────────────────────────────────────
    questionnaire_min_questions: int = 4
    questionnaire_max_questions: int = 7
    questionnaire_entropy_threshold: float = 0.35

    # ── Band buffers ──────────────────────────────────────────────────────
    default_tolerance_buffer: int = 8000
    default_reach_buffer: int = 2000

    # ── Section B ────────────────────────────────────────────────────────
    section_b_interest_n: int = 10     # candidates returned (frontend shows 3, "show more" expands)
    section_b_supernumerary_n: int = 5


settings = Settings()
