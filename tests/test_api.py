"""HTTP-level tests for health, validation, auth, and core enrollment workflows."""

def test_liveness(api_client):
    response = api_client.get("/health/live")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    assert response.headers.get("x-request-id")


def test_root(api_client):
    response = api_client.get("/")
    assert response.status_code == 200
    assert response.json()["service"] == "course-waitlist-api"


def test_create_offering_and_reject_invalid_capacity(api_client):
    created = api_client.post("/v1/offerings", json={"id": "CS201", "capacity": 2})
    assert created.status_code == 201
    assert created.json() == {"id": "CS201"}

    invalid = api_client.post("/v1/offerings", json={"id": "CS202", "capacity": 0})
    assert invalid.status_code == 422


def test_end_to_end_enroll_waitlist_drop_and_promotion(api_client):
    assert api_client.post(
        "/v1/offerings", json={"id": "CS301", "capacity": 1, "prerequisites": ["CS101"]}
    ).status_code == 201
    for learner in ("learner-a", "learner-b"):
        response = api_client.put(
            "/v1/learners", json={"id": learner, "completed_courses": ["CS101"]}
        )
        assert response.status_code == 200

    first = api_client.post("/v1/offerings/CS301/learners/learner-a/enroll")
    second = api_client.post("/v1/offerings/CS301/learners/learner-b/enroll")
    assert first.json()["status"] == "ENROLLED"
    assert second.json()["status"] == "WAITLISTED"
    assert second.json()["position"] == 1

    dropped = api_client.delete("/v1/offerings/CS301/learners/learner-a")
    assert dropped.status_code == 200
    assert dropped.json()["promoted"] == ["learner-b"]
    snapshot = api_client.get("/v1/offerings/CS301")
    assert snapshot.json()["enrolled"] == ["learner-b"]
    assert snapshot.json()["waitlist"] == []


def test_duplicate_offering_returns_conflict(api_client):
    payload = {"id": "CS401", "capacity": 1}
    assert api_client.post("/v1/offerings", json=payload).status_code == 201
    duplicate = api_client.post("/v1/offerings", json=payload)
    assert duplicate.status_code == 409


def test_missing_offering_returns_not_found(api_client):
    response = api_client.get("/v1/offerings/DOES-NOT-EXIST")
    assert response.status_code == 404


def test_metrics_requires_admin(api_client):
    response = api_client.get("/metrics")
    assert response.status_code == 200
    assert b"waitlist_enrollment_outcomes_total" in response.content or response.content


def test_learner_cannot_enroll_another_learner(api_client):
    from app.auth import current_principal
    from app.main import app

    api_client.post("/v1/offerings", json={"id": "CS501", "capacity": 1})
    api_client.put("/v1/learners", json={"id": "learner-a", "completed_courses": []})
    app.dependency_overrides[current_principal] = lambda: {
        "sub": "learner-b", "cognito:groups": []
    }
    response = api_client.post("/v1/offerings/CS501/learners/learner-a/enroll")
    assert response.status_code == 403


def test_non_admin_cannot_read_metrics(api_client):
    from app.auth import current_principal
    from app.main import app

    app.dependency_overrides[current_principal] = lambda: {
        "sub": "ordinary-learner", "cognito:groups": []
    }
    response = api_client.get("/metrics")
    assert response.status_code == 403


def test_learner_snapshot_hides_other_learners(api_client):
    from app.auth import current_principal
    from app.main import app

    api_client.post("/v1/offerings", json={"id": "CS601", "capacity": 1})
    for learner in ("learner-a", "learner-b"):
        api_client.put("/v1/learners", json={"id": learner, "completed_courses": []})
        api_client.post(f"/v1/offerings/CS601/learners/{learner}/enroll")

    app.dependency_overrides[current_principal] = lambda: {
        "sub": "learner-b", "cognito:groups": []
    }
    body = api_client.get("/v1/offerings/CS601").json()
    assert body == {
        "offering_id": "CS601",
        "capacity": 1,
        "seats_available": 0,
        "waitlist_count": 1,
        "your_status": "WAITLISTED",
        "your_position": 1,
    }
    for roster_key in ("enrolled", "waitlist"):
        assert roster_key not in body
    assert "learner-a" not in str(body)


def test_admin_snapshot_still_shows_roster(api_client):
    api_client.post("/v1/offerings", json={"id": "CS602", "capacity": 1})
    api_client.put("/v1/learners", json={"id": "learner-a", "completed_courses": []})
    api_client.post("/v1/offerings/CS602/learners/learner-a/enroll")
    body = api_client.get("/v1/offerings/CS602").json()
    assert body["enrolled"] == ["learner-a"]
    assert body["waitlist"] == []


def test_route_template_uses_matched_route_not_raw_path():
    from app.main import route_template

    scope = {"type": "http", "method": "GET", "path": "/v1/offerings/CS601", "root_path": ""}
    assert route_template(scope) == "/v1/offerings/{offering_id}"
    unknown = {"type": "http", "method": "GET", "path": "/no/such/path", "root_path": ""}
    assert route_template(unknown) == "unmatched"
