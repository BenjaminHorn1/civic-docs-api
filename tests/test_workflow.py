from fastapi.testclient import TestClient

from tests.conftest import actor_headers
from tests.test_applications import create_application


DOCUMENT_PAYLOAD = {
    "original_name": "enrollment-certificate.pdf",
    "document_type": "enrollment_certificate",
    "content_type": "application/pdf",
    "size_bytes": 48_000,
    "checksum_sha256": "a" * 64,
}


def attach_document(client: TestClient, application_id: int) -> dict:
    response = client.post(
        f"/applications/{application_id}/documents",
        headers=actor_headers("student-001", "student"),
        json=DOCUMENT_PAYLOAD,
    )
    assert response.status_code == 201
    return response.json()


def test_complete_submission_review_and_verification_flow(client: TestClient) -> None:
    application = create_application(client)
    document = attach_document(client, application["id"])

    submitted = client.post(
        f"/applications/{application['id']}/submit",
        headers=actor_headers("student-001", "student"),
    )
    verified = client.post(
        f"/documents/{document['id']}/verify",
        headers=actor_headers("reviewer-001", "reviewer"),
    )
    under_review = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"status": "under_review"},
    )
    approved = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"status": "approved"},
    )

    assert submitted.json()["status"] == "submitted"
    assert verified.status_code == 200
    assert verified.json()["is_verified"] is True
    assert verified.json()["verified_by"] == "reviewer-001"
    assert under_review.json()["status"] == "under_review"
    assert approved.json()["status"] == "approved"


def test_documents_support_filters_and_pagination(client: TestClient) -> None:
    application = create_application(client)
    attach_document(client, application["id"])

    response = client.get(
        f"/applications/{application['id']}/documents"
        "?document_type=enrollment_certificate&verified=false&limit=10",
        headers=actor_headers("student-001", "student"),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["document_type"] == "enrollment_certificate"


def test_student_can_remove_document_from_draft(client: TestClient) -> None:
    application = create_application(client)
    document = attach_document(client, application["id"])

    deleted = client.delete(
        f"/documents/{document['id']}",
        headers=actor_headers("student-001", "student"),
    )
    listed = client.get(
        f"/applications/{application['id']}/documents",
        headers=actor_headers("student-001", "student"),
    )

    assert deleted.status_code == 204
    assert listed.json()["total"] == 0


def test_document_validation_rejects_paths_and_unsupported_types(
    client: TestClient,
) -> None:
    application = create_application(client)
    invalid = {**DOCUMENT_PAYLOAD, "original_name": "../secret.pdf"}
    path_response = client.post(
        f"/applications/{application['id']}/documents",
        headers=actor_headers("student-001", "student"),
        json=invalid,
    )
    type_response = client.post(
        f"/applications/{application['id']}/documents",
        headers=actor_headers("student-001", "student"),
        json={**DOCUMENT_PAYLOAD, "content_type": "text/plain"},
    )

    assert path_response.status_code == 422
    assert type_response.status_code == 422


def test_student_cannot_review_and_invalid_transition_is_rejected(
    client: TestClient,
) -> None:
    application = create_application(client)
    forbidden = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("student-001", "student"),
        json={"status": "approved"},
    )
    conflict = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"status": "approved"},
    )

    assert forbidden.status_code == 403
    assert conflict.status_code == 409


def test_application_cannot_be_approved_with_unverified_documents(
    client: TestClient,
) -> None:
    application = create_application(client)
    attach_document(client, application["id"])
    client.post(
        f"/applications/{application['id']}/submit",
        headers=actor_headers("student-001", "student"),
    )

    response = client.post(
        f"/applications/{application['id']}/review",
        headers=actor_headers("reviewer-001", "reviewer"),
        json={"status": "approved"},
    )

    assert response.status_code == 409
    assert "must be verified" in response.json()["detail"]
