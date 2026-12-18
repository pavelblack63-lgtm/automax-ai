"""One-time bootstrap for the first organization owner."""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.auth.models import Membership, Role, User
from app.auth.passwords import hash_password
from app.branches.models import Branch
from app.tenants.models import Organization


class BootstrapError(Exception):
    pass


def bootstrap_owner(
    session: Session,
    *,
    organization_name: str,
    branch_name: str,
    email: str,
    password: str,
    timezone: str = "Europe/Moscow",
) -> tuple[Organization, Branch, User]:
    if session.in_transaction():
        raise BootstrapError("Bootstrap requires a clean session with no active transaction")
    normalized_email = email.strip().lower()
    if not normalized_email or "@" not in normalized_email:
        raise BootstrapError("A valid owner email is required")
    if not organization_name.strip() or not branch_name.strip():
        raise BootstrapError("Organization and branch names are required")

    password_hash = hash_password(password)
    try:
        with session.begin():
            connection = session.connection()
            if connection.dialect.name == "sqlite":
                connection.exec_driver_sql("BEGIN IMMEDIATE")
            elif connection.dialect.name == "postgresql":
                connection.exec_driver_sql("SELECT pg_advisory_xact_lock(726175504141) ")
            if session.scalar(select(User.id).limit(1)) is not None:
                raise BootstrapError("Bootstrap is only allowed before the first user exists")
            organization = Organization(name=organization_name.strip(), timezone=timezone, is_active=True)
            session.add(organization)
            session.flush()
            branch = Branch(
                organization_id=organization.id,
                name=branch_name.strip(),
                timezone=timezone,
                is_active=True,
            )
            user = User(email=normalized_email, password_hash=password_hash, is_active=True)
            session.add_all([branch, user])
            session.flush()
            session.add(Membership(
                organization_id=organization.id,
                branch_id=None,
                user_id=user.id,
                role=Role.OWNER.value,
            ))
            session.flush()
            return organization, branch, user
    except Exception:
        session.rollback()
        raise
