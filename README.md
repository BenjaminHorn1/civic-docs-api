# Civic Docs API

A small, production-minded REST API for managing document-based civic or student
applications. It models a complete workflow: a student creates an application and
attaches document metadata, a reviewer validates it, and an administrator can inspect
an immutable-style audit trail.

This is an independent portfolio project built with **synthetic data**. It does not
contain real citizen records, uploaded files, or code from a previous employer.

## Why this project

Document workflows look simple until permissions, lifecycle rules, traceability, and
search become requirements. This project demonstrates those backend concerns in a
scope that remains easy to run and review.

The API is useful as a reference implementation for scholarships, permits, grants,
onboarding, or any process where documents move from submission to review.

## Highlights

- REST endpoints with generated OpenAPI documentation
- Role-based permissions for `student`, `reviewer`, and `admin`
- Explicit state transitions: `draft` → `submitted` → `under_review` → final decision
- Validated document metadata, including MIME type, size, and SHA-256 checksum
- Filtered and paginated application, document, and audit searches
- Audit events written in the same transaction as every mutation
- PostgreSQL row locks serialize workflow mutations around each application
- SQLAlchemy models that run with SQLite locally and PostgreSQL in Docker
- Readiness check that verifies database connectivity
- Automated tests, linting, coverage, and GitHub Actions CI
- Non-root Docker image and a two-service Compose environment

## Architecture

```mermaid
flowchart LR
    Client["API client / Swagger UI"] --> FastAPI["FastAPI routes"]
    FastAPI --> Identity["Header identity dependency"]
    FastAPI --> Workflow["Authorization and workflow rules"]
    Workflow --> ORM["SQLAlchemy session"]
    Workflow --> Audit["Transactional audit writer"]
    Audit --> ORM
    ORM --> SQLite[("SQLite — local/tests")]
    ORM --> Postgres[("PostgreSQL — Docker")]
```

The route layer validates requests and enforces access rules. SQLAlchemy provides a
single persistence interface for both supported databases. Audit events share the
business transaction, so a successful change and its trace are committed together.

## Domain model

```mermaid
erDiagram
    APPLICATION ||--o{ DOCUMENT : contains
    APPLICATION {
        int id PK
        string student_id
        string title
        string status
        datetime created_at
    }
    DOCUMENT {
        int id PK
        int application_id FK
        string document_type
        string checksum_sha256
        bool is_verified
    }
    AUDIT_EVENT {
        int id PK
        string actor_id
        string action
        string entity_type
        int entity_id
        json details
    }
```

## Stack

- Python 3.12
- FastAPI and Pydantic
- SQLAlchemy 2
- SQLite and PostgreSQL
- Pytest, pytest-cov, and Ruff
- Docker, Docker Compose, and GitHub Actions

## Quick start with Docker

The fastest path starts both the API and PostgreSQL:

```bash
docker compose up --build
```

Then open:

- Interactive API: <http://localhost:8000/docs>
- Alternative API reference: <http://localhost:8000/redoc>
- Health check: <http://localhost:8000/health>

Stop the services with `docker compose down`. Add `-v` only when you intentionally
want to remove the local PostgreSQL volume.

## Local development

Create an isolated environment and install the project:

```bash
python -m venv .venv
# macOS/Linux: source .venv/bin/activate
# PowerShell:   .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -e ".[dev]"
```

Copy `.env.example` to `.env` if you want to change the defaults, then export those
values in your shell. The default database is `sqlite:///./civic_docs.db`, so no
external service is needed for local development.

Run the API:

```bash
uvicorn app.main:app --reload
```

Run quality checks:

```bash
ruff check .
pytest --cov=app --cov-report=term-missing
```

## Demo authentication

Protected endpoints require two headers:

| Header | Example | Purpose |
|---|---|---|
| `X-Actor-Id` | `student-001` | Synthetic caller identifier |
| `X-Actor-Role` | `student` | One of `student`, `reviewer`, or `admin` |

This is deliberately **not production authentication**. It makes authorization rules
easy to inspect without hiding the core project behind an identity provider. In a
real system, the dependency in `app/auth.py` would verify an OAuth2/OIDC token and
derive the actor from trusted claims; clients would never choose their own role.

## API workflow

### 1. Create an application as a student

```bash
curl -X POST http://localhost:8000/applications \
  -H "Content-Type: application/json" \
  -H "X-Actor-Id: student-001" \
  -H "X-Actor-Role: student" \
  -d '{
    "title": "Housing scholarship 2026",
    "description": "Synthetic application for the demo environment."
  }'
```

Example response:

```json
{
  "id": 1,
  "student_id": "student-001",
  "title": "Housing scholarship 2026",
  "description": "Synthetic application for the demo environment.",
  "status": "draft",
  "created_at": "2026-08-02T18:00:00Z",
  "updated_at": "2026-08-02T18:00:00Z"
}
```

### 2. Attach synthetic document metadata

The API records metadata and a generated storage key; it does not accept or persist
file bytes.

```bash
curl -X POST http://localhost:8000/applications/1/documents \
  -H "Content-Type: application/json" \
  -H "X-Actor-Id: student-001" \
  -H "X-Actor-Role: student" \
  -d '{
    "original_name": "enrollment-certificate.pdf",
    "document_type": "enrollment_certificate",
    "content_type": "application/pdf",
    "size_bytes": 48000,
    "checksum_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
  }'
```

### 3. Submit, verify, and review

```bash
curl -X POST http://localhost:8000/applications/1/submit \
  -H "X-Actor-Id: student-001" -H "X-Actor-Role: student"

curl -X POST http://localhost:8000/documents/1/verify \
  -H "X-Actor-Id: reviewer-001" -H "X-Actor-Role: reviewer"

curl -X POST http://localhost:8000/applications/1/review \
  -H "Content-Type: application/json" \
  -H "X-Actor-Id: reviewer-001" \
  -H "X-Actor-Role: reviewer" \
  -d '{"status":"approved"}'
```

### 4. Inspect the audit trail as an admin

```bash
curl "http://localhost:8000/audit-events?entity_type=application&entity_id=1" \
  -H "X-Actor-Id: admin-001" -H "X-Actor-Role: admin"
```

## Endpoint summary

| Method | Path | Allowed roles | Description |
|---|---|---|---|
| `GET` | `/health` | Public | Check API and database readiness |
| `POST` | `/applications` | Student | Create a draft application |
| `GET` | `/applications` | All | Search with status, owner, limit, and offset |
| `GET` | `/applications/{id}` | Owner/reviewer/admin | Read an application |
| `PATCH` | `/applications/{id}` | Owner/admin | Edit a draft |
| `POST` | `/applications/{id}/submit` | Owner | Submit a draft containing a document |
| `POST` | `/applications/{id}/review` | Reviewer/admin | Move through valid review states |
| `POST` | `/applications/{id}/documents` | Owner | Add validated document metadata |
| `GET` | `/applications/{id}/documents` | Owner/reviewer/admin | Filter and paginate documents |
| `DELETE` | `/documents/{id}` | Owner | Remove metadata while still in draft |
| `POST` | `/documents/{id}/verify` | Reviewer/admin | Verify metadata while submitted or under review |
| `GET` | `/audit-events` | Admin | Search the audit trail |

The OpenAPI schema at `/openapi.json` is the source of truth for request and response
fields.

## Business rules worth testing

- A student cannot read or change another student's application.
- Only draft applications can be edited or receive/remove documents.
- An application needs at least one document before submission.
- A reviewer cannot verify a document before submission.
- Documents cannot be verified after an application is approved or rejected.
- An application cannot be approved while any attached document is unverified.
- Final decisions cannot transition back into review.
- Only administrators can search audit events.
- File paths and unsupported MIME types are rejected at the API boundary.

The test suite covers both the successful workflow and representative authorization,
validation, filtering, and state-transition failures.

## Project structure

```text
app/
├── auth.py                  # actor extraction and role dependencies
├── audit.py                 # transactional audit helper
├── config.py                # environment configuration
├── database.py              # engine and session lifecycle
├── main.py                  # application composition and lifespan
├── models.py                # SQLAlchemy entities
├── schemas.py               # Pydantic contracts and validation
└── routers/
    ├── applications.py      # application workflow
    ├── audit_events.py      # admin audit search
    ├── documents.py         # document metadata workflow
    └── health.py            # database readiness check
tests/                       # isolated API and workflow tests
.github/workflows/ci.yml     # lint and coverage on every change
Dockerfile                   # non-root application image
docker-compose.yml           # API + PostgreSQL development stack
```

## Engineering decisions and trade-offs

**Synchronous SQLAlchemy.** The workflow is database-bound and intentionally small.
The synchronous API is easier to inspect and test while still matching the needs of
this service. Async SQLAlchemy would make sense after measuring concurrent I/O.

**Metadata instead of file uploads.** Object storage is outside this repository's
scope. A production version would upload directly to S3-compatible storage with
short-lived signed URLs, verify the server-side checksum, scan files, and store only
the storage key here.

**Application-level authorization.** Ownership checks are explicit and close to each
use case. At larger scale they could move into a policy service, with PostgreSQL row
security as an additional boundary.

**Automatic table creation.** `AUTO_CREATE_DB=true` keeps the demo one-command. A
deployed service should use versioned Alembic migrations and set it to `false`.

**Concurrent workflow mutations.** Mutations of an existing application or its
documents lock the parent application first. PostgreSQL implements this with
`SELECT ... FOR UPDATE`, so state checks, document checks, business writes, and audit
events remain serialized within one transaction. Document routes reload and lock the
document only after the parent lock is held, avoiding stale writes and keeping a
consistent application-then-document lock order. SQLite does not provide equivalent
row-level locking; it remains a convenient local and unit-test backend, while the
concurrent workflow contract targets PostgreSQL.

**Audit history is append-oriented, not tamper-proof.** The API does not expose audit
mutation endpoints, but database administrators could still alter rows. Higher-risk
systems would use restricted database grants and an external append-only sink.

## What this repository demonstrates

- Turning a real-world process into normalized entities and explicit state changes
- Designing REST contracts with useful validation and predictable HTTP errors
- Distinguishing authentication from authorization
- Preventing cross-user access and invalid lifecycle transitions
- Keeping traceability consistent with transactional business writes
- Supporting two SQL databases through configuration rather than conditional routes
- Shipping tests, containers, health checks, and CI with the application code
- Documenting limitations instead of disguising demo shortcuts as production features

## Roadmap

1. Add Alembic migrations and a PostgreSQL integration-test job.
2. Replace demo headers with OIDC/JWT verification.
3. Add object-storage signed uploads, checksum verification, and malware scanning.
4. Use idempotency keys for create/submit operations.
5. Add structured logs, request IDs, metrics, and OpenTelemetry traces.
6. Add PostgreSQL integration tests for lock contention and lock-wait telemetry.

## License

MIT © 2026 Elias Benjamin Horn. See [LICENSE](LICENSE).
