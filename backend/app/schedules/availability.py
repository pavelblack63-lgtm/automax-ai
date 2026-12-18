from __future__ import annotations

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.schedules.models import EmployeeSchedule, ScheduleException


class ScheduleUnavailableError(Exception):
    pass


def utc_interval_to_local(start_at: datetime, end_at: datetime, tz_name: str) -> tuple[datetime, datetime]:
    zone = ZoneInfo(tz_name)
    return start_at.astimezone(zone), end_at.astimezone(zone)


def employee_covers_interval(
    session: Session,
    *,
    organization_id: int,
    employee_id: int,
    branch_timezone: str,
    reserved_starts_at: datetime,
    reserved_ends_at: datetime,
) -> bool:
    local_start, local_end = utc_interval_to_local(reserved_starts_at, reserved_ends_at, branch_timezone)
    schedule = session.scalar(select(EmployeeSchedule).where(
        EmployeeSchedule.organization_id == organization_id,
        EmployeeSchedule.employee_id == employee_id,
        EmployeeSchedule.weekday == local_start.weekday(),
        EmployeeSchedule.is_active.is_(True),
    ).order_by(EmployeeSchedule.work_start.asc()).limit(1))
    if schedule is None:
        return False

    day = local_start.date()
    shift_start = datetime.combine(day, schedule.work_start, tzinfo=ZoneInfo(branch_timezone))
    shift_end = datetime.combine(day, schedule.work_end, tzinfo=ZoneInfo(branch_timezone))
    if local_start < shift_start or local_end > shift_end:
        return False

    exceptions = session.scalars(select(ScheduleException).where(
        ScheduleException.organization_id == organization_id,
        ScheduleException.employee_id == employee_id,
        ScheduleException.starts_at < reserved_ends_at,
        ScheduleException.ends_at > reserved_starts_at,
    )).all()
    return not bool(exceptions)


def resource_covers_interval(
    session: Session,
    *,
    organization_id: int,
    resource_id: int,
    branch_timezone: str,
    reserved_starts_at: datetime,
    reserved_ends_at: datetime,
) -> bool:
    exceptions = session.scalars(select(ScheduleException).where(
        ScheduleException.organization_id == organization_id,
        ScheduleException.resource_id == resource_id,
        ScheduleException.starts_at < reserved_ends_at,
        ScheduleException.ends_at > reserved_starts_at,
    )).all()
    return not bool(exceptions)
