import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app.auth.bootstrap import BootstrapError, bootstrap_owner
from app.auth.models import Membership, User
from app.auth.passwords import verify_password
from app.tenants.models import Base, Organization, Branch


def test_first_owner_bootstrap_and_one_time_guard():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    try:
        org, branch, owner = bootstrap_owner(
            session,
            organization_name="Test Garage",
            branch_name="Main",
            email="OWNER@EXAMPLE.TEST",
            password="secure-test-password",
        )
        assert org.name == "Test Garage"
        assert branch.organization_id == org.id
        assert owner.email == "owner@example.test"
        assert owner.password_hash != "secure-test-password"
        assert verify_password("secure-test-password", owner.password_hash)
        membership = session.scalar(select(Membership).where(Membership.user_id == owner.id))
        assert membership.role == "OWNER"
        assert membership.branch_id is None
        session.commit()

        with pytest.raises(BootstrapError):
            bootstrap_owner(
                session,
                organization_name="Second Garage",
                branch_name="Second",
                email="second@example.test",
                password="another-secure-password",
            )
        assert session.query(Organization).count() == 1
    finally:
        session.close()
        engine.dispose()
