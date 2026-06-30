"""Two-tier model router: fast (Llama 4 Scout) for classification, quality (Llama 3.3 70B) for explanations."""
from __future__ import annotations

from app.config import settings


def select_model(task: str) -> str:
    """Select Groq model based on task.

    Args:
        task: 'explain' (high quality) or 'classify' (fast/cheap)

    Returns:
        Model identifier for the Groq API.
    """
    if task == "explain":
        return settings.groq_quality_model
    elif task == "classify":
        return settings.groq_fast_model
    else:
        # Default to quality for unknown tasks
        return settings.groq_quality_model


def estimate_tokens(text: str) -> int:
    """Rough token estimate (1 token ≈ 4 chars for English)."""
    return len(text) // 4 + 100  # add buffer for role/format tokens
