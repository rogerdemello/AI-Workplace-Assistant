"""Regressions found by running the complete flows against the live local app."""
from tests.test_audit_ai_rag import _add_doc, mock_ai  # noqa: F401


def _say(client, headers, cid, text):
    r = client.post(f"/api/v1/chat/conversations/{cid}/respond", headers=headers, json={"message": text})
    assert r.status_code == 200, r.text
    return r.json()


def _start(client, headers):
    r = client.post("/api/v1/chat/conversations/start", headers=headers, json={})
    assert r.status_code == 200, r.text
    return r.json()["conversation_id"]


def test_short_leave_reason_that_looks_like_a_leave_type_is_kept(client, auth_headers):
    """'fever' is a sick-leave keyword; as the answer to "what's the reason?" it must fill the reason."""
    cid = _start(client, auth_headers)
    _say(client, auth_headers, cid, "I want to apply for leave from 2026-12-28 to 2026-12-29")
    _say(client, auth_headers, cid, "sick")
    out = _say(client, auth_headers, cid, "fever")
    assert "reason" not in out["response"].lower().split("?")[0] or "Reason: fever" in out["response"]
    assert "Reason: fever" in out["response"], out["response"]
    assert "Not specified" not in out["response"]


def test_policy_advisor_turn_is_answered_from_the_knowledge_base(client, auth_headers, db, test_user, mock_ai):
    _add_doc(db, test_user, "Onboarding", "After confirmation, the notice period is 60 days for all employees.")
    cid = _start(client, auth_headers)
    out = _say(client, auth_headers, cid, "What is the notice period after confirmation?")
    assert "60 days" in out["response"], out["response"]
    assert out["advisor"]["key"] == "policy"


def test_career_gap_is_shown_when_designation_is_not_a_level_title(db, test_user):
    from app.models.data_assist import CareerLevel, EmployeeSkill
    from app.services.data_assist import career_report

    test_user.designation = "Team Member"
    db.add_all([
        CareerLevel(track="Eng", title="Engineer", rank=1, description="d", required_skills=[{"skill": "Python", "level": 3}]),
        CareerLevel(track="Eng", title="Senior Engineer", rank=2, description="d",
                    required_skills=[{"skill": "Python", "level": 4}, {"skill": "Mentoring", "level": 2}]),
        EmployeeSkill(user_id=test_user.id, skill="Python", proficiency=3),
    ])
    db.commit()
    report = career_report(db, test_user)
    assert report["current_level"]["title"] == "Engineer" and report["current_level_inferred"] is True
    assert report["target_level"]["title"] == "Senior Engineer"
    assert {g["skill"] for g in report["skills_gap"]} == {"Python", "Mentoring"}
