"""
Minimal API layer for the frontend dashboard.
Wraps existing agent tool functions as HTTP endpoints.
"""
import json
import logging
from typing import Optional
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from tools.resume_parser import parse_resume
from tools.jd_parser import parse_jd
from tools.match_pipeline import run_match_pipeline
from tools.profile_manager import get_profile, update_profile
from tools.strategy_manager import set_strategy, get_strategy
from tools.resume_generator import generate_resume_version
from tools.application_manager import save_application, query_applications, update_application_status
from tools.feedback_dashboard import submit_feedback, get_application_dashboard
from tools.job_search import search_jobs
from tools.eval_dashboard import record_evaluation, get_eval_dashboard

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1")


def _invoke(tool, args: dict) -> dict:
    """Safely invoke a @tool-decorated function via .invoke()."""
    try:
        result = tool.invoke(args)
        if isinstance(result, str):
            return json.loads(result)
        return result
    except json.JSONDecodeError:
        return {"raw": result if isinstance(result, str) else str(result)}
    except Exception as e:
        logger.error(f"Tool invoke error: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


# ─── Request Models ───────────────────────────────────────────────

class ParseResumeReq(BaseModel):
    resume_text: str

class ParseJDReq(BaseModel):
    jd_text: str

class MatchPipelineReq(BaseModel):
    profile_id: int
    jd_ids: str
    weights_override: Optional[str] = None

class UpdateProfileReq(BaseModel):
    profile_id: int
    updates: str = Field(description="JSON string of fields to update")

class SetStrategyReq(BaseModel):
    candidate_id: int
    current_goal: str = ""
    weights: str = Field(default='{"skill": 0.40, "industry": 0.15, "salary": 0.15, "location": 0.10, "company_pref": 0.10, "years": 0.10}')
    must_have: str = "[]"
    nice_to_have: str = "[]"
    deal_breakers: str = "[]"

class GenerateResumeReq(BaseModel):
    profile_id: int
    jd_id: int

class SaveApplicationReq(BaseModel):
    candidate_id: int
    company_name: str
    position_title: str
    jd_text: str = ""
    jd_id: int = 0
    match_score: float = 0
    status: str = "suggested"

class UpdateAppStatusReq(BaseModel):
    application_id: int
    new_status: str

class SubmitFeedbackReq(BaseModel):
    candidate_id: int
    jd_id: int
    feedback_type: str
    feedback_detail: str = ""

class SearchJobsReq(BaseModel):
    profile_id: int
    keywords: str = ""

class RecordEvalReq(BaseModel):
    prompt_version: str
    test_case_name: str = ""
    jd_parse_accuracy: float = 0
    skill_miss_rate: float = 0
    error_match_rate: float = 0
    no_evidence_rate: float = 0
    top_k_accuracy: float = 0
    notes: str = ""


# ─── Resume & JD Parsing ─────────────────────────────────────────

@router.post("/parse-resume")
async def api_parse_resume(req: ParseResumeReq):
    return _invoke(parse_resume, {"resume_text": req.resume_text})

@router.post("/parse-jd")
async def api_parse_jd(req: ParseJDReq):
    return _invoke(parse_jd, {"jd_text": req.jd_text})


# ─── Match Pipeline ──────────────────────────────────────────────

@router.post("/match")
async def api_match(req: MatchPipelineReq):
    args = {"profile_id": req.profile_id, "jd_ids": req.jd_ids}
    if req.weights_override:
        args["weights_override"] = req.weights_override
    return _invoke(run_match_pipeline, args)


# ─── Profile Management ──────────────────────────────────────────

@router.get("/profile/{profile_id}")
async def api_get_profile(profile_id: int):
    return _invoke(get_profile, {"profile_id": profile_id})

@router.post("/profile/update")
async def api_update_profile(req: UpdateProfileReq):
    return _invoke(update_profile, {"profile_id": req.profile_id, "updates": req.updates})


# ─── Strategy Management ─────────────────────────────────────────

@router.get("/strategy/{candidate_id}")
async def api_get_strategy(candidate_id: int):
    return _invoke(get_strategy, {"candidate_id": candidate_id})

@router.post("/strategy")
async def api_set_strategy(req: SetStrategyReq):
    return _invoke(set_strategy, {
        "candidate_id": req.candidate_id,
        "current_goal": req.current_goal,
        "weights": req.weights,
        "must_have": req.must_have,
        "nice_to_have": req.nice_to_have,
        "deal_breakers": req.deal_breakers,
    })


# ─── Resume Generation ───────────────────────────────────────────

@router.post("/generate-resume")
async def api_generate_resume(req: GenerateResumeReq):
    return _invoke(generate_resume_version, {"profile_id": req.profile_id, "jd_id": req.jd_id})


# ─── Application Management ──────────────────────────────────────

@router.post("/application")
async def api_save_application(req: SaveApplicationReq):
    return _invoke(save_application, {
        "candidate_id": req.candidate_id,
        "company_name": req.company_name,
        "position_title": req.position_title,
        "jd_text": req.jd_text,
        "jd_id": req.jd_id,
        "match_score": req.match_score,
        "status": req.status,
    })

@router.get("/applications/{candidate_id}")
async def api_query_applications(candidate_id: int, status: Optional[str] = None):
    args = {"candidate_id": candidate_id}
    if status:
        args["status"] = status
    return _invoke(query_applications, args)

@router.put("/application/status")
async def api_update_app_status(req: UpdateAppStatusReq):
    return _invoke(update_application_status, {
        "application_id": req.application_id,
        "new_status": req.new_status,
    })


# ─── Feedback ────────────────────────────────────────────────────

@router.post("/feedback")
async def api_submit_feedback(req: SubmitFeedbackReq):
    return _invoke(submit_feedback, {
        "candidate_id": req.candidate_id,
        "jd_id": req.jd_id,
        "feedback_type": req.feedback_type,
        "feedback_detail": req.feedback_detail,
    })

@router.get("/dashboard/{candidate_id}")
async def api_get_dashboard(candidate_id: int):
    return _invoke(get_application_dashboard, {"candidate_id": candidate_id})


# ─── Job Search ──────────────────────────────────────────────────

@router.post("/search-jobs")
async def api_search_jobs(req: SearchJobsReq):
    args = {"profile_id": req.profile_id}
    if req.keywords:
        args["keywords"] = req.keywords
    return _invoke(search_jobs, args)


# ─── Evaluation Dashboard ────────────────────────────────────────

@router.post("/eval")
async def api_record_eval(req: RecordEvalReq):
    return _invoke(record_evaluation, {
        "prompt_version": req.prompt_version,
        "test_case_name": req.test_case_name,
        "jd_parse_accuracy": req.jd_parse_accuracy,
        "skill_miss_rate": req.skill_miss_rate,
        "error_match_rate": req.error_match_rate,
        "no_evidence_rate": req.no_evidence_rate,
        "top_k_accuracy": req.top_k_accuracy,
        "notes": req.notes,
    })

@router.get("/eval/dashboard")
async def api_get_eval_dashboard():
    return _invoke(get_eval_dashboard, {})
