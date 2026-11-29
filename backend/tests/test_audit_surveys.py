"""Audit P0-16: survey integrity (one response per user, validated answers, real sentiment)."""
QS = [
    {"id": "score", "type": "rating", "question": "Rate us (0-10)", "required": True},
    {"id": "pick", "type": "choice", "question": "Pick", "options": ["a", "b"], "required": False},
]


def _make(client, hdr, **kw):
    body = {"title": "Pulse", "questions": QS, "allow_anonymous": True}
    body.update(kw)
    return client.post("/api/v1/surveys", json=body, headers=hdr)


def test_create_validation(client, hr_auth_headers):
    assert _make(client, hr_auth_headers, title="").status_code == 422
    assert _make(client, hr_auth_headers, questions=[]).status_code == 422
    assert _make(client, hr_auth_headers, questions=[{"id": "a", "question": "x"}, {"id": "a", "question": "y"}]).status_code == 422
    assert _make(client, hr_auth_headers).status_code == 201


def test_one_response_per_user_even_anonymous(client, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers).json()["id"]
    url = f"/api/v1/surveys/{sid}/respond"
    r = client.post(url, json={"responses": {"score": 9}, "anonymous": True}, headers=auth_headers)
    assert r.status_code == 201 and r.json()["anonymous"] is True
    assert client.post(url, json={"responses": {"score": 1}}, headers=auth_headers).status_code == 409
    rows = client.get(f"/api/v1/surveys/{sid}/responses", headers=hr_auth_headers).json()
    assert rows["total_responses"] == 1 and rows["responses"][0]["user_id"] is None


def test_answers_validated_against_questions(client, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers).json()["id"]
    url = f"/api/v1/surveys/{sid}/respond"
    assert client.post(url, json={"responses": {"zzz": "x" * 6000}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {"pick": "a"}}, headers=auth_headers).status_code == 422  # missing required
    assert client.post(url, json={"responses": {"score": 99}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {"score": 7, "pick": "c"}}, headers=auth_headers).status_code == 422
    assert client.post(url, json={"responses": {"score": 7, "pick": "a"}}, headers=auth_headers).status_code == 201


def test_hr_summary_sentiment_from_answers_not_turnout(client, db, hr_auth_headers, auth_headers):
    sid = _make(client, hr_auth_headers).json()["id"]
    summary = {s["id"]: s for s in client.get("/api/v1/surveys/hr-summary", headers=hr_auth_headers).json()}
    assert summary[sid]["sentiment"] == "no_data"
    client.post(f"/api/v1/surveys/{sid}/respond", json={"responses": {"score": 1}}, headers=auth_headers)
    summary = {s["id"]: s for s in client.get("/api/v1/surveys/hr-summary", headers=hr_auth_headers).json()}
    # 1 respondent out of 2 active users (100% turnout would have said "positive"); low score says at_risk
    assert summary[sid]["sentiment"] == "at_risk"
    assert summary[sid]["responses"] == 1
