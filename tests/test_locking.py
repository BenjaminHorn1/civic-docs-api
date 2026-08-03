from typing import Any

from sqlalchemy.dialects import postgresql

from app.routers.applications import get_application_or_404
from app.routers.documents import get_locked_document_and_application_or_404


class CapturingSession:
    def __init__(self, responses: list[object]) -> None:
        self.responses = iter(responses)
        self.statements: list[Any] = []

    def scalar(self, statement: Any) -> object:
        self.statements.append(statement)
        return next(self.responses)


def postgres_sql(statement: Any) -> str:
    return str(statement.compile(dialect=postgresql.dialect())).upper()


def test_application_mutation_lookup_uses_a_postgres_row_lock() -> None:
    db = CapturingSession([object()])

    get_application_or_404(db, 7, for_update=True)  # type: ignore[arg-type]

    assert "FROM APPLICATIONS" in postgres_sql(db.statements[0])
    assert "FOR UPDATE" in postgres_sql(db.statements[0])


def test_document_mutation_locks_parent_before_reloading_document() -> None:
    db = CapturingSession([3, object(), object()])

    get_locked_document_and_application_or_404(db, 11)  # type: ignore[arg-type]

    sql = [postgres_sql(statement) for statement in db.statements]
    assert "FROM DOCUMENTS" in sql[0]
    assert "FOR UPDATE" not in sql[0]
    assert "FROM APPLICATIONS" in sql[1]
    assert "FOR UPDATE" in sql[1]
    assert "FROM DOCUMENTS" in sql[2]
    assert "FOR UPDATE" in sql[2]
