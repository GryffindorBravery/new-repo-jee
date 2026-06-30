"""Questionnaire Agent: adaptive branching question router."""
from __future__ import annotations

import json
import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class QuestionnaireState:
    """Session state for a user's questionnaire progress."""

    session_id: str
    current_question_id: str
    answers: dict[str, str] = field(default_factory=dict)  # q_id -> chosen option id
    cluster_scores: dict[str, float] = field(default_factory=dict)  # cluster -> cumulative weight
    progress_count: int = 0

    def to_dict(self) -> dict:
        return {
            "session_id": self.session_id,
            "current_question_id": self.current_question_id,
            "answers": self.answers,
            "cluster_scores": self.cluster_scores,
            "progress_count": self.progress_count,
        }


class QuestionnaireRouter:
    """Routes through branching questionnaire based on user answers."""

    def __init__(self):
        self.schema = self._load_schema()
        self.sessions: dict[str, QuestionnaireState] = {}

    def _load_schema(self) -> dict:
        """Load questionnaire schema from JSON."""
        path = settings.data_dir / "questionnaire_schema.json"
        if not path.exists():
            logger.error(f"Questionnaire schema not found at {path}")
            return {}
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def start_session(self) -> QuestionnaireState:
        """Create a new questionnaire session and return the first question."""
        state = QuestionnaireState(
            session_id=str(uuid.uuid4()),
            current_question_id="q1_career_vision",
            cluster_scores={}
        )
        self.sessions[state.session_id] = state
        return state

    def get_current_question(self, state: QuestionnaireState) -> dict:
        """Get the question object for the current question ID."""
        questions = self.schema.get("questions", {})
        q_id = state.current_question_id
        if q_id not in questions:
            logger.error(f"Question {q_id} not found in schema")
            return {}
        return questions[q_id]

    def answer_question(
        self, session_id: str, answer_id: str
    ) -> Optional[QuestionnaireState]:
        """Process an answer and advance to the next question.

        Returns:
            Updated QuestionnaireState, or None if session not found.
        """
        if session_id not in self.sessions:
            return None

        state = self.sessions[session_id]
        question = self.get_current_question(state)
        if not question:
            return None

        # Find the chosen option
        chosen_option = None
        for opt in question.get("options", []):
            if opt["id"] == answer_id:
                chosen_option = opt
                break

        if not chosen_option:
            logger.warning(f"Invalid answer {answer_id} for question {state.current_question_id}")
            return state

        # Record answer
        state.answers[state.current_question_id] = answer_id
        state.progress_count += 1

        # Accumulate cluster scores
        for cluster, delta in chosen_option.get("cluster_delta", {}).items():
            state.cluster_scores[cluster] = state.cluster_scores.get(cluster, 0.0) + delta

        # Move to next question
        next_q = chosen_option.get("next")
        if next_q is None:
            # Questionnaire complete; finalize cluster scores
            state.current_question_id = None
            self._finalize_cluster_scores(state)
        else:
            state.current_question_id = next_q

        return state

    def _finalize_cluster_scores(self, state: QuestionnaireState) -> None:
        """Normalize cluster scores to [0, 1] range."""
        total = sum(state.cluster_scores.values())
        if total > 0:
            for cluster in state.cluster_scores:
                state.cluster_scores[cluster] = round(
                    state.cluster_scores[cluster] / total, 3
                )

    def get_final_interests(self, session_id: str) -> dict[str, float]:
        """Get final interest cluster weights (only after questionnaire complete)."""
        if session_id not in self.sessions:
            return {}
        state = self.sessions[session_id]
        if state.current_question_id is not None:
            return {}  # Still in progress
        return state.cluster_scores


# Global instance
_router: Optional[QuestionnaireRouter] = None


def get_questionnaire_router() -> QuestionnaireRouter:
    global _router
    if _router is None:
        _router = QuestionnaireRouter()
    return _router
