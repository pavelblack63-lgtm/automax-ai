from fastapi import Depends, Header, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Membership, User
from app.auth.tokens import decode_access_token
from app.branches.models import Branch
from app.core.database import get_db

_bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    session: Session = Depends(get_db),
) -> User:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=401, detail="Authentication required", headers={"WWW-Authenticate": "Bearer"})
    try:
        user_id = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise HTTPException(status_code=401, detail="Invalid or expired access token", headers={"WWW-Authenticate": "Bearer"}) from exc
    user = session.get(User, user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=401, detail="User is inactive or does not exist")
    return user


def require_role(*allowed_roles: str):
    def dependency(
        user: User = Depends(current_user),
        session: Session = Depends(get_db),
        organization_header: str | None = Header(default=None, alias="X-Organization-ID"),
    ) -> dict:
        requested_organization = None
        if organization_header:
            try:
                requested_organization = int(organization_header)
            except ValueError as exc:
                raise HTTPException(status_code=400, detail="X-Organization-ID must be an integer") from exc
        membership = session.scalar(select(Membership).where(
            Membership.user_id == user.id,
            Membership.organization_id == requested_organization,
        ).limit(1)) if requested_organization is not None else None
        if organization_header is None:
            memberships = session.scalars(select(Membership).where(Membership.user_id == user.id)).all()
            if len({m.organization_id for m in memberships}) == 1:
                membership = next(iter(memberships), None)
        if membership is None:
            raise HTTPException(status_code=403, detail="Organization membership required")
        if membership.role not in allowed_roles:
            raise HTTPException(status_code=403, detail="Role is not allowed for this action")
        return {"organization_id": membership.organization_id, "user_id": user.id, "role": membership.role}

    return dependency


def tenant_context(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
    organization_header: str | None = Header(default=None, alias="X-Organization-ID"),
    branch_header: str | None = Header(default=None, alias="X-Branch-ID"),
) -> dict:
    memberships = session.scalars(select(Membership).where(Membership.user_id == user.id)).all()
    if not memberships:
        raise HTTPException(status_code=403, detail="User has no organization membership")

    if organization_header is None:
        organization_ids = sorted({m.organization_id for m in memberships})
        if len(organization_ids) != 1:
            raise HTTPException(status_code=400, detail="X-Organization-ID is required when user belongs to multiple organizations")
        organization_id = organization_ids[0]
    else:
        try:
            organization_id = int(organization_header)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="X-Organization-ID must be an integer") from exc

    scoped_memberships = [m for m in memberships if m.organization_id == organization_id]
    if not scoped_memberships:
        raise HTTPException(status_code=403, detail="User is not a member of this organization")

    branch_id: int | None = None
    if branch_header is not None:
        try:
            branch_id = int(branch_header)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail="X-Branch-ID must be an integer") from exc
        branch = session.scalar(select(Branch).where(Branch.id == branch_id, Branch.organization_id == organization_id))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found in this organization")
        if not any(m.branch_id is None or m.branch_id == branch_id for m in scoped_memberships):
            raise HTTPException(status_code=403, detail="User has no access to this branch")
    else:
        branch_scopes = {m.branch_id for m in scoped_memberships if m.branch_id is not None}
        if len(branch_scopes) == 1 and all(m.branch_id is not None for m in scoped_memberships):
            branch_id = next(iter(branch_scopes))

    # Finish the authorization read transaction before a booking starts its own
    # atomic transaction; create_booking revalidates membership inside that tx.
    session.commit()
    return {"organization_id": organization_id, "user_id": user.id, "branch_id": branch_id}
