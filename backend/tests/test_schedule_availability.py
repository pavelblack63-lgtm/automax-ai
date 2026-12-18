from datetime import datetime, time, timezone

from sqlalchemy import create_engine
from sqlalchemy.orm import Session

from app.employees.models import Employee
from app.schedules.availability import employee_covers_interval, resource_covers_interval
from app.schedules.models import EmployeeSchedule, ScheduleException
from app.tenants.models import Base, Branch, Organization
import app.services.models
import app.employees.models
import app.resources.models


def test_employee_schedule_and_exception():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="Europe/Moscow")
    session.add(org)
    session.flush()
    branch = Branch(organization_id=org.id, name="Branch", timezone="Europe/Moscow", is_active=True)
    employee = Employee(organization_id=org.id, branch_id=1, first_name="Ivan", last_name="Master", is_active=True)
    session.add_all([branch])
    session.flush()
    employee.branch_id = branch.id
    session.add(employee)
    session.flush()
    session.add(EmployeeSchedule(
        organization_id=org.id,
        employee_id=employee.id,
        weekday=0,
        work_start=time(9, 0),
        work_end=time(18, 0),
        is_active=True,
    ))
    session.commit()

    monday = datetime(2026, 12, 21, 7, tzinfo=timezone.utc)
    assert employee_covers_interval(
        session,
        organization_id=org.id,
        employee_id=employee.id,
        branch_timezone="Europe/Moscow",
        reserved_starts_at=monday,
        reserved_ends_at=datetime(2026, 12, 21, 8, tzinfo=timezone.utc),
    )

    session.add(ScheduleException(
        organization_id=org.id,
        employee_id=employee.id,
        starts_at=datetime(2026, 12, 21, 8, tzinfo=timezone.utc),
        ends_at=datetime(2026, 12, 21, 9, tzinfo=timezone.utc),
        reason="Vacation",
    ))
    session.commit()

    assert not employee_covers_interval(
        session,
        organization_id=org.id,
        employee_id=employee.id,
        branch_timezone="Europe/Moscow",
        reserved_starts_at=datetime(2026, 12, 21, 8, 30, tzinfo=timezone.utc),
        reserved_ends_at=datetime(2026, 12, 21, 9, 30, tzinfo=timezone.utc),
    )


def test_resource_exception_is_respected():
    engine = create_engine("sqlite://")
    Base.metadata.create_all(engine)
    session = Session(engine, expire_on_commit=False)
    org = Organization(name="Org", timezone="UTC")
    session.add(org)
    session.flush()
    session.add(ScheduleException(
        organization_id=org.id,
        resource_id=42,
        starts_at=datetime(2026, 12, 21, 10, tzinfo=timezone.utc),
        ends_at=datetime(2026, 12, 21, 12, tzinfo=timezone.utc),
        reason="Maintenance",
    ))
    session.commit()
    assert not resource_covers_interval(
        session,
        organization_id=org.id,
        resource_id=42,
        branch_timezone="UTC",
        reserved_starts_at=datetime(2026, 12, 21, 10, 30, tzinfo=timezone.utc),
        reserved_ends_at=datetime(2026, 12, 21, 11, tzinfo=timezone.utc),
    )
