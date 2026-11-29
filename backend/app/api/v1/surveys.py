from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
from sqlalchemy.orm import Session
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.exc import IntegrityError
import hashlib
import hmac
from typing import List, Optional, Dict, Any
from uuid import UUID

from ...database import get_db
from ...auth import get_current_user
from ...models.user import User, UserRole, UserStatus
from ...config import settings
from ...models.survey import Survey, SurveyResponse, SurveyParticipation

router = APIRouter(prefix="/surveys", tags=["surveys"])


class SurveyQuestion(BaseModel):
    id: str
    type: str  # "text", "rating", "choice", "multiple_choice"
    question: str
    options: Optional[List[str]] = None
    required: bool = True


def _check_questions(questions):
    if questions is None:
        return questions
    if not questions or len(questions) > 100:
        raise ValueError("A survey needs between 1 and 100 questions")
    seen = set()
    for q in questions:
        qid = q.get("id")
        if not isinstance(qid, str) or not qid.strip() or len(qid) > 64:
            raise ValueError("Every question needs a short string 'id'")
        if qid in seen:
            raise ValueError(f"Duplicate question id: {qid}")
        seen.add(qid)
        if not isinstance(q.get("question"), str) or not q["question"].strip():
            raise ValueError(f"Question {qid} needs 'question' text")
    return questions


class SurveyCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    questions: List[Dict[str, Any]]
    allow_anonymous: bool = False
    survey_type: Optional[str] = Field(default=None, max_length=32)
    # False saves the survey as a draft (inactive, no responses); PATCH is_active=true publishes it.
    is_active: bool = True

    _v_questions = field_validator("questions")(lambda cls, v: _check_questions(v))


class SurveyUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=255)
    description: Optional[str] = Field(default=None, max_length=2000)
    questions: Optional[List[Dict[str, Any]]] = None
    is_active: Optional[bool] = None
    allow_anonymous: Optional[bool] = None

    _v_questions = field_validator("questions")(lambda cls, v: _check_questions(v))


class SurveyResponseModel(BaseModel):
    id: UUID
    title: str
    description: Optional[str]
    questions: List[Dict[str, Any]]
    is_active: bool
    allow_anonymous: bool
    survey_type: Optional[str] = None
    created_by: Optional[UUID]
    created_at: Any

    model_config = ConfigDict(from_attributes=True)


class SurveyListResponse(BaseModel):
    id: UUID
    title: str
    description: Optional[str]
    is_active: bool
    allow_anonymous: bool
    survey_type: Optional[str] = None
    created_at: Any

    model_config = ConfigDict(from_attributes=True)


class SurveyRespond(BaseModel):
    responses: Dict[str, Any]
    anonymous: bool = False


class SurveyResponseCreate(BaseModel):
    survey_id: UUID
    responses: Dict[str, Any]


@router.post("", response_model=SurveyResponseModel, status_code=status.HTTP_201_CREATED)
def create_survey(
    survey: SurveyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Create a new survey (Admin only)."""
    if current_user.role not in ["admin", "hr"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and HR can create surveys"
        )
    
    new_survey = Survey(
        title=survey.title,
        description=survey.description,
        questions=survey.questions,
        allow_anonymous=survey.allow_anonymous,
        survey_type=survey.survey_type,
        is_active=survey.is_active,
        created_by=current_user.id
    )
    
    db.add(new_survey)
    db.commit()
    db.refresh(new_survey)
    
    return new_survey


@router.get("", response_model=List[SurveyListResponse])
def list_surveys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    active_only: bool = True
):
    """List all surveys. Employees see active surveys, admins see all."""
    query = db.query(Survey)
    
    if active_only:
        query = query.filter(Survey.is_active == True)
    
    surveys = query.order_by(Survey.created_at.desc()).all()
    return surveys


@router.get("/all", response_model=List[SurveyListResponse])
def list_all_surveys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """List all surveys including inactive ones (Admin/HR only)."""
    if current_user.role not in ["admin", "hr"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and HR can view all surveys"
        )
    
    surveys = db.query(Survey).order_by(Survey.created_at.desc()).all()
    return surveys


class SurveyHrSummaryItem(BaseModel):
    id: str
    title: str
    audience: str
    responses: int
    invited: int
    sentiment: str
    status: str
    closed_at: Optional[str] = None
    allow_anonymous: bool = False
    question_count: int = 0


@router.get("/hr-summary", response_model=List[SurveyHrSummaryItem])
def hr_survey_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """HR dashboard: surveys with response counts vs active employee headcount."""
    if current_user.role not in [UserRole.admin, UserRole.hr]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only HR or admin can view survey summary",
        )

    invited = (
        db.query(func.count(User.id))
        .filter(User.role.in_([UserRole.employee, UserRole.manager]), User.status == UserStatus.active)
        .scalar()
        or 0
    )

    surveys = db.query(Survey).order_by(Survey.created_at.desc()).all()
    out: List[SurveyHrSummaryItem] = []
    for s in surveys:
        rows = db.query(SurveyResponse.responses).filter(SurveyResponse.survey_id == s.id).all()
        rc = len(rows)
        sentiment = _survey_sentiment(s.questions or [], [r[0] or {} for r in rows])
        # An inactive survey nobody answered is a draft (never published, or closed before any response).
        st = "live" if s.is_active else ("closed" if rc else "draft")
        out.append(
            SurveyHrSummaryItem(
                id=str(s.id),
                title=s.title,
                audience="All employees",
                responses=int(rc),
                invited=int(invited),
                sentiment=sentiment,
                status=st,
                closed_at=None if (s.is_active or st == "draft") else (s.created_at.isoformat() if s.created_at else None),
                allow_anonymous=bool(s.allow_anonymous),
                question_count=len(s.questions or []),
            )
        )
    return out


def _survey_sentiment(questions: List[Dict[str, Any]], answers: List[Dict[str, Any]]) -> str:
    """Sentiment from what people actually answered (rating questions), not from turnout.

    Returns "no_data" when there are no numeric answers to base a label on.
    """
    by_id = {q.get("id"): q for q in questions if isinstance(q, dict)}
    scores: List[float] = []
    for ans in answers:
        for qid, value in ans.items():
            q = by_id.get(qid)
            if not q or q.get("type") not in ("rating", "scale", "nps"):
                continue
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                continue
            top = q.get("max")
            if not isinstance(top, (int, float)) or top <= 0:
                top = 10 if (value > 5 or "0\u201310" in str(q.get("question", "")) or "0-10" in str(q.get("question", ""))) else 5
            scores.append(max(0.0, min(1.0, float(value) / float(top))))
    if not scores:
        return "no_data"
    avg = sum(scores) / len(scores)
    if avg >= 0.75:
        return "positive"
    if avg >= 0.55:
        return "neutral"
    if avg >= 0.35:
        return "watch"
    return "at_risk"


def _participant_hash(survey_id: UUID, user_id: UUID) -> str:
    return hmac.new(
        settings.SECRET_KEY.encode("utf-8"), f"survey:{survey_id}:{user_id}".encode("utf-8"), hashlib.sha256
    ).hexdigest()


def _validate_answers(questions: List[Dict[str, Any]], answers: Dict[str, Any]) -> None:
    by_id = {q.get("id"): q for q in questions if isinstance(q, dict)}
    if not answers:
        raise HTTPException(status_code=422, detail="No answers supplied")
    unknown = [k for k in answers if k not in by_id]
    if unknown:
        raise HTTPException(status_code=422, detail=f"Unknown question id(s): {', '.join(map(str, unknown[:5]))}")
    for qid, q in by_id.items():
        value = answers.get(qid)
        if q.get("required") is True and (value is None or value == "" or value == []):
            raise HTTPException(status_code=422, detail=f"Answer required for question '{qid}'")
        if value is None:
            continue
        qtype = q.get("type")
        if qtype in ("rating", "scale", "nps"):
            if isinstance(value, bool) or not isinstance(value, (int, float)):
                raise HTTPException(status_code=422, detail=f"Question '{qid}' needs a numeric answer")
            top = q.get("max") if isinstance(q.get("max"), (int, float)) else 10
            bottom = q.get("min") if isinstance(q.get("min"), (int, float)) else 0
            if value < bottom or value > top:
                raise HTTPException(status_code=422, detail=f"Question '{qid}' is out of range")
        elif qtype in ("choice", "single_choice") and q.get("options"):
            if value not in q["options"]:
                raise HTTPException(status_code=422, detail=f"Question '{qid}' has an invalid option")
        elif qtype == "multiple_choice" and q.get("options"):
            if not isinstance(value, list) or any(v not in q["options"] for v in value):
                raise HTTPException(status_code=422, detail=f"Question '{qid}' has an invalid option")
        elif isinstance(value, str) and len(value) > 4000:
            raise HTTPException(status_code=422, detail=f"Answer to '{qid}' is too long")


MIN_GROUP_SIZE = 5  # results for fewer responses are suppressed so nobody can be singled out
_NUMERIC_TYPES = ("rating", "scale", "nps")
_CHOICE_TYPES = ("choice", "single_choice", "multiple_choice")


def _is_num(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _q_bounds(q: Dict[str, Any]) -> tuple:
    top = q.get("max") if _is_num(q.get("max")) else 10
    bottom = q.get("min") if _is_num(q.get("min")) else 0
    return int(bottom), int(top)


def _question_results(q: Dict[str, Any], answers: List[Any]) -> Dict[str, Any]:
    qtype = q.get("type")
    out: Dict[str, Any] = {
        "id": q.get("id"),
        "question": q.get("question"),
        "type": qtype,
        "answered": len(answers),
    }
    if qtype in _NUMERIC_TYPES:
        nums = [float(a) for a in answers if _is_num(a)]
        bottom, top = _q_bounds(q)
        out["min"], out["max"] = bottom, top
        out["distribution"] = [
            {"value": v, "count": sum(1 for n in nums if round(n) == v)} for v in range(bottom, top + 1)
        ]
        out["average"] = round(sum(nums) / len(nums), 2) if nums else None
        if qtype == "nps" and nums:
            promoters = sum(1 for n in nums if n >= 9)
            detractors = sum(1 for n in nums if n <= 6)
            out["enps"] = {
                "score": round((promoters - detractors) * 100 / len(nums)),
                "promoters": promoters,
                "passives": len(nums) - promoters - detractors,
                "detractors": detractors,
            }
    elif qtype in _CHOICE_TYPES:
        counts: Dict[str, int] = {opt: 0 for opt in (q.get("options") or [])}
        for a in answers:
            for choice in (a if isinstance(a, list) else [a]):
                if isinstance(choice, str):
                    counts[choice] = counts.get(choice, 0) + 1
        out["options"] = [{"option": k, "count": v} for k, v in counts.items()]
    else:
        # Free text: only the strings, alphabetical (no ordering that leaks submission time), never ids.
        out["texts"] = sorted(
            (a.strip() for a in answers if isinstance(a, str) and a.strip()), key=lambda t: t.lower()
        )
    return out


@router.get("/mine")
def my_surveys(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Active surveys for the signed-in person, with whether they already answered (no aggregate stats)."""
    surveys = db.query(Survey).filter(Survey.is_active == True).order_by(Survey.created_at.desc()).all()  # noqa: E712
    out = []
    for s in surveys:
        answered = (
            db.query(SurveyParticipation.id)
            .filter(
                SurveyParticipation.survey_id == s.id,
                SurveyParticipation.participant_hash == _participant_hash(s.id, current_user.id),
            )
            .first()
            is not None
        )
        out.append(
            {
                "id": str(s.id),
                "title": s.title,
                "description": s.description,
                "allow_anonymous": bool(s.allow_anonymous),
                "question_count": len(s.questions or []),
                "answered": answered,
                "created_at": s.created_at.isoformat() if s.created_at else None,
            }
        )
    return out


@router.get("/{survey_id}/results")
def survey_results(
    survey_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Aggregated results (HR/admin). Never exposes respondent ids; fewer than 5 responses are suppressed."""
    if current_user.role not in [UserRole.admin, UserRole.hr]:
        raise HTTPException(status_code=403, detail="Only admins and HR can view survey results")
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")

    rows = (
        db.query(SurveyResponse.responses, SurveyResponse.created_at)
        .filter(SurveyResponse.survey_id == survey_id)
        .all()
    )
    n = len(rows)
    invited = (
        db.query(func.count(User.id))
        .filter(User.role.in_([UserRole.employee, UserRole.manager]), User.status == UserStatus.active)
        .scalar()
        or 0
    )
    result: Dict[str, Any] = {
        "survey_id": str(survey.id),
        "title": survey.title,
        "is_active": bool(survey.is_active),
        "anonymous": bool(survey.allow_anonymous),
        "response_count": n,
        "invited": int(invited),
        "response_rate": min(100, round(n * 100 / invited)) if invited else 0,
        "min_group_size": MIN_GROUP_SIZE,
        "suppressed": n < MIN_GROUP_SIZE,
        "questions": [],
        "trend": [],
    }
    questions = [q for q in (survey.questions or []) if isinstance(q, dict)]
    if n < MIN_GROUP_SIZE:
        result["questions"] = [
            {"id": q.get("id"), "question": q.get("question"), "type": q.get("type"), "suppressed": True}
            for q in questions
        ]
        return result

    answer_sets = [(r[0] or {}) for r in rows]
    for q in questions:
        values = [a.get(q.get("id")) for a in answer_sets if a.get(q.get("id")) not in (None, "", [])]
        result["questions"].append(_question_results(q, values))
    result["sentiment"] = _survey_sentiment(questions, answer_sets)

    # Trend: cumulative responses and running average score (0-100), averages only once >= 5 responses are in.
    numeric = {q.get("id"): _q_bounds(q) for q in questions if q.get("type") in _NUMERIC_TYPES}
    ordered = sorted(rows, key=lambda r: r[1] or 0)
    by_day: Dict[str, Dict[str, Any]] = {}
    cum, total_score, scored = 0, 0.0, 0
    for answers, created in ordered:
        cum += 1
        for qid, (lo, hi) in numeric.items():
            v = (answers or {}).get(qid)
            if _is_num(v) and hi > lo:
                total_score += (float(v) - lo) / (hi - lo)
                scored += 1
        day = created.date().isoformat() if created else "unknown"
        by_day[day] = {
            "date": day,
            "cumulative_responses": cum,
            "average_score": round(total_score * 100 / scored) if (scored and cum >= MIN_GROUP_SIZE) else None,
        }
    result["trend"] = list(by_day.values())
    return result


@router.get("/{survey_id}", response_model=SurveyResponseModel)
def get_survey(
    survey_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get survey details by ID."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    return survey


@router.patch("/{survey_id}", response_model=SurveyResponseModel)
def update_survey(
    survey_id: UUID,
    survey_update: SurveyUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Update a survey (Admin only)."""
    if current_user.role not in ["admin", "hr"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and HR can update surveys"
        )
    
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    if survey_update.title is not None:
        survey.title = survey_update.title
    if survey_update.description is not None:
        survey.description = survey_update.description
    if survey_update.questions is not None:
        survey.questions = survey_update.questions
    if survey_update.is_active is not None:
        survey.is_active = survey_update.is_active
    if survey_update.allow_anonymous is not None:
        survey.allow_anonymous = survey_update.allow_anonymous
    
    db.commit()
    db.refresh(survey)
    
    return survey


@router.delete("/{survey_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_survey(
    survey_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Delete a survey (Admin only)."""
    if current_user.role not in ["admin", "hr"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and HR can delete surveys"
        )
    
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    db.delete(survey)
    db.commit()
    
    return None


@router.post("/{survey_id}/respond", status_code=status.HTTP_201_CREATED)
def respond_survey(
    survey_id: UUID,
    response: SurveyRespond,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Submit a survey response (one per person per survey)."""
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")

    if not survey.is_active:
        raise HTTPException(status_code=400, detail="Survey is no longer active")

    _validate_answers(survey.questions or [], response.responses)

    is_anonymous = bool(survey.allow_anonymous and response.anonymous)
    user_id = None if is_anonymous else current_user.id

    # Claim the participation slot first; the unique key makes this race-safe.
    db.add(SurveyParticipation(survey_id=survey_id, participant_hash=_participant_hash(survey_id, current_user.id)))
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409, detail="You have already responded to this survey")

    survey_response = SurveyResponse(
        survey_id=survey_id,
        user_id=user_id,
        responses=response.responses
    )
    db.add(survey_response)
    db.commit()
    db.refresh(survey_response)

    return {
        "id": survey_response.id,
        "status": "submitted",
        "anonymous": is_anonymous
    }


@router.get("/{survey_id}/responses")
def get_survey_responses(
    survey_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """Get all responses for a survey (Admin/HR only)."""
    if current_user.role not in ["admin", "hr"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only admins and HR can view survey responses"
        )
    
    survey = db.query(Survey).filter(Survey.id == survey_id).first()
    if not survey:
        raise HTTPException(status_code=404, detail="Survey not found")
    
    responses = db.query(SurveyResponse).filter(
        SurveyResponse.survey_id == survey_id
    ).all()
    
    return {
        "survey_id": survey_id,
        "survey_title": survey.title,
        "total_responses": len(responses),
        "responses": [
            {
                "id": r.id,
                "user_id": r.user_id,
                "responses": r.responses,
                "created_at": r.created_at
            }
            for r in responses
        ]
    }
