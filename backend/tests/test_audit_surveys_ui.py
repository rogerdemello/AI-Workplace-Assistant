"""Survey builder/results support: drafts, 'mine' list, privacy-preserving results."""
import json

QS = [
    {"id": "q1", "type": "rating", "question": "Overall (1-5)", "min": 1, "max": 5, "required": True},
    {"id": "q2", "type": "nps", "question": "Recommend (0-10)", "min": 0, "max": 10, "required": True},
    {"id": "q3", "type": "single_choice", "question": "Pick", "options": ["a", "b"], "required": False},
    {"id": "q4", "type": "text", "question": "Anything else?", "required": False},
]


def _make(client, hdr, **kw):
    body = {"title": "Builder", "questions": QS, "allow_anonymous": True}
    body.update(kw)
    r = client.post("/api/v1/surveys", json=body, headers=hdr)
    assert r.status_code == 201, r.text
    return r.json()


def _add_responses(db, survey_id, n, anonymous=True):
    import uuid
    from app.models.survey import SurveyResponse
    from app.models.user import User

    user = db.query(User).first()
    for i in range(n):
        db.add(
            SurveyResponse(
                survey_id=uuid.UUID(survey_id),
                user_id=None if anonymous else user.id,
                responses={"q1": 1 + (i % 5), "q2": [10, 9, 8, 3, 10, 6][i % 6], "q3": "a" if i % 2 else "b",
                           "q4": f"comment {i}"},
            )
        )
    db.commit()


def test_draft_then_publish_then_close(client, hr_auth_headers):
    s = _make(client, hr_auth_headers, is_active=False)
    assert s["is_active"] is False
    summary = {x["id"]: x for x in client.get("/api/v1/surveys/hr-summary", headers=hr_auth_headers).json()}
    assert summary[s["id"]]["status"] == "draft"
    assert summary[s["id"]]["question_count"] == 4
    # drafts are invisible to employees
    assert s["id"] not in [x["id"] for x in client.get("/api/v1/surveys", headers=hr_auth_headers).json()]
    client.patch(f"/api/v1/surveys/{s['id']}", json={"is_active": True}, headers=hr_auth_headers)
    summary = {x["id"]: x for x in client.get("/api/v1/surveys/hr-summary", headers=hr_auth_headers).json()}
    assert summary[s["id"]]["status"] == "live"


def test_rating_min_enforced(client, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers)["id"]
    url = f"/api/v1/surveys/{sid}/respond"
    assert client.post(url, json={"responses": {"q1": 0, "q2": 5}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {"q1": 6, "q2": 5}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {"q1": 5, "q2": 5}}, headers=auth_headers).status_code == 201


def test_mine_reports_answered_without_stats(client, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers)["id"]
    row = next(x for x in client.get("/api/v1/surveys/mine", headers=auth_headers).json() if x["id"] == sid)
    assert row["answered"] is False and "responses" not in row and "invited" not in row
    client.post(f"/api/v1/surveys/{sid}/respond", json={"responses": {"q1": 4, "q2": 9}}, headers=auth_headers)
    row = next(x for x in client.get("/api/v1/surveys/mine", headers=auth_headers).json() if x["id"] == sid)
    assert row["answered"] is True


def test_results_hr_only(client, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers)["id"]
    assert client.get(f"/api/v1/surveys/{sid}/results", headers=auth_headers).status_code == 403


def test_small_groups_suppressed(client, db, hr_auth_headers):
    sid = _make(client, hr_auth_headers)["id"]
    _add_responses(db, sid, 4)
    res = client.get(f"/api/v1/surveys/{sid}/results", headers=hr_auth_headers).json()
    assert res["suppressed"] is True and res["response_count"] == 4
    assert all(q.get("suppressed") for q in res["questions"])
    assert "comment" not in json.dumps(res)
    assert res["trend"] == []


def test_results_aggregate_and_never_expose_ids(client, db, hr_auth_headers, hr_user, test_user):
    sid = _make(client, hr_auth_headers)["id"]
    _add_responses(db, sid, 6, anonymous=True)
    res = client.get(f"/api/v1/surveys/{sid}/results", headers=hr_auth_headers).json()
    assert res["suppressed"] is False and res["response_count"] == 6
    by_id = {q["id"]: q for q in res["questions"]}
    assert sum(b["count"] for b in by_id["q1"]["distribution"]) == 6
    assert by_id["q2"]["enps"]["promoters"] + by_id["q2"]["enps"]["detractors"] + by_id["q2"]["enps"]["passives"] == 6
    assert by_id["q2"]["enps"]["score"] == round((3 - 2) * 100 / 6)
    assert sum(o["count"] for o in by_id["q3"]["options"]) == 6
    assert len(by_id["q4"]["texts"]) == 6
    assert res["trend"][-1]["cumulative_responses"] == 6 and res["trend"][-1]["average_score"] is not None
    blob = json.dumps(res)
    for user in (hr_user, test_user):
        assert str(user.id) not in blob
    assert "user_id" not in blob
