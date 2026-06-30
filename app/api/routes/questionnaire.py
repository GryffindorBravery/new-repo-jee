"""Questionnaire endpoints for adaptive interest assessment."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.intelligence.questionnaire_agent import get_questionnaire_router

router = APIRouter()

MAX_STAGES = 7


def _build_option(opt: dict) -> dict:
    return {
        "id": opt["id"],
        "label": opt.get("label", ""),
        "description": opt.get("description", ""),
        "emoji": opt.get("emoji", ""),
    }


class QuestionnaireStartResponse(BaseModel):
    session_id: str
    question_id: str
    text: str
    help: str = ""
    branch_label: str | None = None
    stage: int = 1
    total_stages: int = MAX_STAGES
    options: list[dict]
    progress: str


class QuestionnaireAnswerRequest(BaseModel):
    session_id: str = Field(..., description="Session ID from start response")
    answer_id: str = Field(..., description="Chosen option ID")


class QuestionnaireAnswerResponse(BaseModel):
    session_id: str
    question_id: str | None
    text: str = ""
    help: str = ""
    branch_label: str | None = None
    stage: int = 1
    total_stages: int = MAX_STAGES
    options: list[dict] = []
    progress: str = ""
    is_complete: bool = False
    cluster_scores: dict[str, float] = {}


class QuestionnaireSubmitRequest(BaseModel):
    session_id: str
    jee_mains_rank: int = Field(..., ge=1, le=2_000_000)
    jee_adv_rank: int | None = Field(default=None, ge=1, le=2_000_000)
    gender: str = Field(...)
    home_state: str = Field(...)
    limit: int = Field(default=200, ge=1, le=500)


@router.post("/questionnaire/start", response_model=QuestionnaireStartResponse)
def start_questionnaire() -> QuestionnaireStartResponse:
    router_inst = get_questionnaire_router()
    state = router_inst.start_session()
    question = router_inst.get_current_question(state)
    if not question:
        raise HTTPException(status_code=500, detail="Failed to load first question")

    stage = question.get("stage", 1)
    return QuestionnaireStartResponse(
        session_id=state.session_id,
        question_id=state.current_question_id,
        text=question.get("text", ""),
        help=question.get("help", ""),
        branch_label=question.get("branch_label"),
        stage=stage,
        total_stages=MAX_STAGES,
        options=[_build_option(o) for o in question.get("options", [])],
        progress=f"{stage}/{MAX_STAGES}",
    )


@router.post("/questionnaire/answer", response_model=QuestionnaireAnswerResponse)
def answer_question(req: QuestionnaireAnswerRequest) -> QuestionnaireAnswerResponse:
    router_inst = get_questionnaire_router()
    state = router_inst.answer_question(req.session_id, req.answer_id)
    if state is None:
        raise HTTPException(status_code=404, detail="Session not found")

    if state.current_question_id is None:
        return QuestionnaireAnswerResponse(
            session_id=state.session_id,
            question_id=None,
            text="",
            progress="Complete",
            stage=MAX_STAGES,
            total_stages=MAX_STAGES,
            is_complete=True,
            cluster_scores=state.cluster_scores,
        )

    question = router_inst.get_current_question(state)
    if not question:
        raise HTTPException(status_code=500, detail="Failed to load next question")

    stage = question.get("stage", state.progress_count + 1)
    branch_label = question.get("branch_label")

    # Try to infer branch from cluster scores
    if not branch_label and state.cluster_scores:
        top_cluster = max(state.cluster_scores, key=state.cluster_scores.get)
        branch_map = {
            "tech_builder": "Tech Builder",
            "ai_research": "AI Researcher",
            "product_builder": "Product Builder",
            "researcher": "Researcher",
            "entrepreneur": "Entrepreneur",
            "leader": "Leader",
            "maker": "Maker",
            "semiconductor": "Semiconductor",
            "robotics": "Robotics",
            "energy": "Energy / EV",
            "biomedical": "Biomedical",
            "core_engineering": "Core Engineering",
            "explorer": "Explorer",
        }
        branch_label = branch_map.get(top_cluster)

    return QuestionnaireAnswerResponse(
        session_id=state.session_id,
        question_id=state.current_question_id,
        text=question.get("text", ""),
        help=question.get("help", ""),
        branch_label=branch_label,
        stage=stage,
        total_stages=MAX_STAGES,
        options=[_build_option(o) for o in question.get("options", [])],
        progress=f"{stage}/{MAX_STAGES}",
        is_complete=False,
        cluster_scores=state.cluster_scores,
    )


@router.post("/questionnaire/submit")
def submit_questionnaire(req: QuestionnaireSubmitRequest):
    router_inst = get_questionnaire_router()
    state = router_inst.sessions.get(req.session_id)

    if state is None or state.current_question_id is not None:
        raise HTTPException(
            status_code=400,
            detail="Questionnaire not complete. Please finish all questions first.",
        )

    interests = state.cluster_scores

    from app.api.routes.predict import predict
    from app.api.schemas import PredictRequest

    predict_req = PredictRequest(
        jee_adv_rank=req.jee_adv_rank,
        jee_mains_rank=req.jee_mains_rank,
        gender=req.gender,
        home_state=req.home_state,
        interests=interests,
        limit=req.limit,
    )
    return predict(predict_req)
