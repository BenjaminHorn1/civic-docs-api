"""Small, explicit role model for the demo API.

Identity is supplied through headers so the repository can focus on authorization
rules. A real deployment would replace this dependency with verified JWT/OIDC claims.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, HTTPException, status

from app.schemas import Role


@dataclass(frozen=True, slots=True)
class Actor:
    id: str
    role: Role


def get_actor(
    x_actor_id: Annotated[str, Header(alias="X-Actor-Id", min_length=1, max_length=80)],
    x_actor_role: Annotated[Role, Header(alias="X-Actor-Role")],
) -> Actor:
    actor_id = x_actor_id.strip()
    if not actor_id:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="X-Actor-Id cannot be blank",
        )
    return Actor(id=actor_id, role=x_actor_role)


def require_roles(*roles: Role):
    """Build a dependency that only permits the specified roles."""

    def check_role(actor: Annotated[Actor, Depends(get_actor)]) -> Actor:
        if actor.role not in roles:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="This action is not allowed for the current role",
            )
        return actor

    return check_role
