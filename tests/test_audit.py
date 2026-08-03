from fastapi.testclient import TestClient

from tests.conftest import actor_headers
from tests.test_applications import create_application


def test_admin_can_filter_audit_trail(client: TestClient) -> None:
    application = create_application(client)

    response = client.get(
        f"/audit-events?action=application.created&entity_id={application['id']}",
        headers=actor_headers("admin-001", "admin"),
    )

    assert response.status_code == 200
    assert response.json()["total"] == 1
    event = response.json()["items"][0]
    assert event["actor_id"] == "student-001"
    assert event["entity_type"] == "application"
    assert event["details"]["status"] == "draft"


def test_non_admin_cannot_read_audit_trail(client: TestClient) -> None:
    response = client.get(
        "/audit-events",
        headers=actor_headers("reviewer-001", "reviewer"),
    )

    assert response.status_code == 403
