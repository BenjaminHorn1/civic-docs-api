from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from app.database import get_db
from app.main import app
from tests.conftest import actor_headers
from tests.test_applications import create_application
from tests.test_workflow import DOCUMENT_PAYLOAD, attach_document


def test_draft_mutations_are_locked_after_submission(client: TestClient) -> None:
    application = create_application(client)
    document = attach_document(client, application["id"])
    client.post(
        f"/applications/{application['id']}/submit",
        headers=actor_headers("student-001", "student"),
    )

    edit_response = client.patch(
        f"/applications/{application['id']}",
        headers=actor_headers("student-001", "student"),
        json={"title": "Too late to edit"},
    )
    attach_response = client.post(
        f"/applications/{application['id']}/documents",
        headers=actor_headers("student-001", "student"),
        json=DOCUMENT_PAYLOAD,
    )
    delete_response = client.delete(
        f"/documents/{document['id']}",
        headers=actor_headers("student-001", "student"),
    )

    assert edit_response.status_code == 409
    assert attach_response.status_code == 409
    assert delete_response.status_code == 409


def test_document_verification_requires_submission_and_is_not_repeatable(
    client: TestClient,
) -> None:
    application = create_application(client)
    document = attach_document(client, application["id"])

    too_early = client.post(
        f"/documents/{document['id']}/verify",
        headers=actor_headers("reviewer-001", "reviewer"),
    )
    client.post(
        f"/applications/{application['id']}/submit",
        headers=actor_headers("student-001", "student"),
    )
    first = client.post(
        f"/documents/{document['id']}/verify",
        headers=actor_headers("reviewer-001", "reviewer"),
    )
    repeated = client.post(
        f"/documents/{document['id']}/verify",
        headers=actor_headers("reviewer-001", "reviewer"),
    )

    assert too_early.status_code == 409
    assert first.status_code == 200
    assert repeated.status_code == 409


def test_document_verification_is_blocked_after_final_decisions(
    client: TestClient,
) -> None:
    for final_status in ("rejected", "approved"):
        application = create_application(client)
        document = attach_document(client, application["id"])
        client.post(
            f"/applications/{application['id']}/submit",
            headers=actor_headers("student-001", "student"),
        )
        if final_status == "approved":
            verified = client.post(
                f"/documents/{document['id']}/verify",
                headers=actor_headers("reviewer-001", "reviewer"),
            )
            assert verified.status_code == 200

        decision = client.post(
            f"/applications/{application['id']}/review",
            headers=actor_headers("reviewer-001", "reviewer"),
            json={"status": final_status},
        )
        attempted_verification = client.post(
            f"/documents/{document['id']}/verify",
            headers=actor_headers("reviewer-001", "reviewer"),
        )

        assert decision.status_code == 200
        assert attempted_verification.status_code == 409
        assert "submitted or under_review" in attempted_verification.json()["detail"]


def test_missing_resources_and_invalid_review_payload_return_clear_errors(
    client: TestClient,
) -> None:
    missing_application = client.get(
        "/applications/999",
        headers=actor_headers("reviewer-001", "reviewer"),
    )
    missing_document = client.post(
        "/documents/999/verify",
        headers=actor_headers("reviewer-001", "reviewer"),
    )
    application = create_application(client)
    invalid_review = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"status": "draft"},
    )

    assert missing_application.status_code == 404
    assert missing_document.status_code == 404
    assert invalid_review.status_code == 422


def test_admin_can_edit_a_student_draft(client: TestClient) -> None:
    application = create_application(client)

    response = client.patch(
        f"/applications/{application['id']}",
        headers=actor_headers("admin-001", "admin"),
        json={"description": "Corrected by an administrator."},
    )

    assert response.status_code == 200
    assert response.json()["description"] == "Corrected by an administrator."


def test_blank_actor_id_is_rejected(client: TestClient) -> None:
    response = client.get(
        "/applications",
        headers={"X-Actor-Id": "   ", "X-Actor-Role": "student"},
    )

    assert response.status_code == 422


def test_health_reports_database_failure(client: TestClient) -> None:
    class BrokenSession:
        def execute(self, _statement: object) -> None:
            raise SQLAlchemyError("synthetic outage")

    def broken_db() -> Generator[BrokenSession, None, None]:
        yield BrokenSession()

    app.dependency_overrides[get_db] = broken_db

    response = client.get("/health")

    assert response.status_code == 503
    assert response.json()["detail"] == "Database is not reachable"
