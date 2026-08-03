from fastapi.testclient import TestClient

from tests.conftest import actor_headers


def create_application(client: TestClient, student_id: str = "student-001") -> dict:
    response = client.post(
        "/applications",
        headers=actor_headers(student_id, "student"),
        json={
            "title": "Housing scholarship 2026",
            "description": "Synthetic request used for API testing.",
        },
    )
    assert response.status_code == 201
    return response.json()


def test_create_update_and_filter_applications(client: TestClient) -> None:
    application = create_application(client)
    second = create_application(client, "student-002")

    updated = client.patch(
        f"/applications/{application['id']}",
        headers=actor_headers("student-001", "student"),
        json={"title": "Updated scholarship request"},
    )
    own_list = client.get(
        "/applications?status=draft&limit=1&offset=0",
        headers=actor_headers("student-001", "student"),
    )
    reviewer_list = client.get(
        f"/applications?student_id={second['student_id']}",
        headers=actor_headers("reviewer-001", "reviewer"),
    )

    assert updated.status_code == 200
    assert updated.json()["title"] == "Updated scholarship request"
    assert own_list.json()["total"] == 1
    assert own_list.json()["items"][0]["student_id"] == "student-001"
    assert reviewer_list.json()["total"] == 1
    assert reviewer_list.json()["items"][0]["id"] == second["id"]


def test_student_cannot_view_another_students_application(client: TestClient) -> None:
    application = create_application(client, "student-owner")

    response = client.get(
        f"/applications/{application['id']}",
        headers=actor_headers("student-other", "student"),
    )

    assert response.status_code == 403
    assert "their own" in response.json()["detail"]


def test_submit_requires_a_document(client: TestClient) -> None:
    application = create_application(client)

    response = client.post(
        f"/applications/{application['id']}/submit",
        headers=actor_headers("student-001", "student"),
    )

    assert response.status_code == 409
    assert "at least one document" in response.json()["detail"]


def test_only_students_can_create_applications(client: TestClient) -> None:
    response = client.post(
        "/applications",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"title": "Not permitted", "description": "Synthetic"},
    )

    assert response.status_code == 403


def test_application_input_validation(client: TestClient) -> None:
    response = client.post(
        "/applications",
        headers=actor_headers("student-001", "student"),
        json={"title": "x", "description": "Synthetic"},
    )

    assert response.status_code == 422
