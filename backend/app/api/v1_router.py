import hmac
import json
from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Request, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.auth.dependencies import current_user, require_role, tenant_context
from app.auth.models import Membership, User
from app.auth.passwords import verify_password
from app.auth.schemas import LoginRequest, TokenResponse, UserInvite, UserUpdate
from app.auth.tokens import TOKEN_TTL_MINUTES, issue_access_token
from app.bookings.models import Booking, BookingSource, BookingStatus
from app.bookings.service import (
    BookingConflictError,
    BookingPermissionError,
    BookingValidationError,
    CreateBooking,
    cancel_booking,
    create_booking,
    reschedule_booking,
)
from app.branches.models import Branch
from app.core.database import get_db
from app.integrations.models import MessengerConnection
from app.integrations.secrets import decrypt_secret, encrypt_secret
from app.integrations.webhook import WebhookReplayError, process_webhook_event
from app.organizations.schemas import OrganizationResponse
from app.clients.models import Client, ClientIdentity
from app.services.models import Service
from app.services.schemas import ServiceCreate, ServiceUpdate
from app.employees.models import Employee
from app.employees.schemas import EmployeeCreate, EmployeeUpdate
from app.resources.models import Resource
from app.resources.schemas import ResourceCreate, ResourceUpdate
from app.schedules.models import EmployeeSchedule, ScheduleException
from app.schedules.availability import employee_covers_interval, resource_covers_interval
from app.tenants.models import Organization

router = APIRouter(prefix="/api/v1")


class BookingCreateRequest(BaseModel):
    branch_id: int = Field(gt=0)
    service_id: int = Field(gt=0)
    client_id: int = Field(gt=0)
    employee_id: int | None = Field(default=None, gt=0)
    resource_id: int | None = Field(default=None, gt=0)
    starts_at: datetime


class BookingRescheduleRequest(BaseModel):
    starts_at: datetime


class BookingCancelRequest(BaseModel):
    reason: str | None = Field(default=None, max_length=500)


class BookingResponse(BaseModel):
    id: int
    organization_id: int
    branch_id: int
    client_id: int
    service_id: int
    employee_id: int | None
    resource_id: int | None
    starts_at: datetime
    ends_at: datetime
    status: BookingStatus
    source: BookingSource

    @classmethod
    def from_model(cls, booking: Booking) -> "BookingResponse":
        return cls(
            id=booking.id,
            organization_id=booking.organization_id,
            branch_id=booking.branch_id,
            client_id=booking.client_id,
            service_id=booking.service_id,
            employee_id=booking.employee_id,
            resource_id=booking.resource_id,
            starts_at=booking.starts_at,
            ends_at=booking.ends_at,
            status=booking.status,
            source=booking.source,
        )


async def _raw_request_body(request: Request) -> bytes:
    return await request.body()


def _has_branch_membership(tenant: dict, branch_id):
    return select(Membership.id).where(
        Membership.user_id == tenant["user_id"],
        Membership.organization_id == tenant["organization_id"],
        (Membership.branch_id.is_(None)) | (Membership.branch_id == branch_id),
    ).exists()


def _booking_scope(tenant: dict):
    filters = [
        Booking.organization_id == tenant["organization_id"],
        _has_branch_membership(tenant, Booking.branch_id),
    ]
    if tenant["branch_id"] is not None:
        filters.append(Booking.branch_id == tenant["branch_id"])
    return filters


def _check_booking_branch(session: Session, tenant: dict, branch_id: int) -> None:
    if (
        tenant["branch_id"] not in (None, branch_id)
        or not session.scalar(select(_has_branch_membership(tenant, branch_id)))
    ):
        raise HTTPException(status_code=403, detail="Branch is outside the authenticated scope")


@router.get("/channel/{channel}/clients/{external_id}/bookings", tags=["channel-bookings"])
def channel_client_bookings(
    channel: str,
    external_id: str,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[BookingResponse]:
    organization_id = tenant["organization_id"]
    provider = channel.upper()
    if provider not in {"TELEGRAM", "MAX"}:
        raise HTTPException(status_code=422, detail="Channel must be TELEGRAM or MAX")
    identity = session.scalar(select(ClientIdentity).where(
        ClientIdentity.organization_id == organization_id,
        ClientIdentity.channel == provider,
        ClientIdentity.external_id == external_id,
    ).limit(1))
    if identity is None:
        raise HTTPException(status_code=404, detail="Client identity not found")
    query = select(Booking).where(
        *_booking_scope(tenant),
        Booking.client_id == identity.client_id,
        Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    )
    rows = session.scalars(query.order_by(Booking.starts_at)).all()
    return [BookingResponse.from_model(row) for row in rows]


@router.post("/integrations/telegram/webhook", tags=["integrations"])
async def telegram_webhook(
    request: Request,
    x_telegram_bot_api_secret_token: str | None = Header(default=None, alias="X-Telegram-Bot-Api-Secret-Token"),
    session: Session = Depends(get_db),
):
    connections = session.scalars(select(MessengerConnection).where(
        MessengerConnection.provider == "TELEGRAM",
        MessengerConnection.is_active.is_(True),
    ).order_by(MessengerConnection.id)).all()

    provided = (x_telegram_bot_api_secret_token or "").encode("utf-8")
    matches = []
    for candidate in connections:
        if not candidate.webhook_secret_enc:
            continue
        try:
            secret = decrypt_secret(candidate.webhook_secret_enc).encode("utf-8")
        except RuntimeError:
            continue
        if secret and provided and hmac.compare_digest(secret, provided):
            matches.append(candidate)

    # A shared webhook secret cannot identify one organization unambiguously.
    if len(matches) != 1:
        raise HTTPException(status_code=403, detail="Invalid or ambiguous Telegram webhook secret")
    connection = matches[0]

    raw = await _raw_request_body(request)
    try:
        payload = json.loads(raw)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail="Invalid Telegram update JSON") from exc
    update_id = payload.get("update_id") if isinstance(payload, dict) else None
    if type(update_id) is not int or update_id < 0:
        raise HTTPException(status_code=400, detail="Invalid Telegram update_id")

    try:
        process_webhook_event(
            session,
            organization_id=connection.organization_id,
            provider="TELEGRAM",
            event_id=str(update_id),
            raw_body=raw,
        )
    except WebhookReplayError:
        return {"status": "duplicate", "processed": False}
    connection.last_event_at = datetime.now(timezone.utc)
    # A receipt is not a completed booking action; no dispatcher runs here.
    return {"status": "accepted", "processed": False}


@router.post("/integrations/max/webhook", tags=["integrations"])
async def max_webhook_placeholder(
    request: Request,
) -> dict:
    raise HTTPException(
        status_code=501,
        detail="MAX webhook integration is pending verification against the current official API documentation",
    )


@router.get("/health", tags=["system"])
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "automax-api"}


@router.post("/auth/login", response_model=TokenResponse, tags=["auth"])
def login(payload: LoginRequest, session: Session = Depends(get_db)) -> TokenResponse:
    email = payload.email.strip().lower()
    user = session.scalar(select(User).where(User.email == email, User.is_active.is_(True)))
    if user is None or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=401, detail="Invalid email or password", headers={"WWW-Authenticate": "Bearer"})
    try:
        token = issue_access_token(user.id)
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Authentication is not configured") from exc
    return TokenResponse(access_token=token, expires_in=TOKEN_TTL_MINUTES * 60)


@router.get("/auth/me", tags=["auth"])
def me(user: User = Depends(current_user)) -> dict:
    return {"id": user.id, "email": user.email}


@router.get("/users", tags=["users"])
def list_users(
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[dict]:
    memberships = session.scalars(select(Membership).where(Membership.organization_id == tenant["organization_id"])).all()
    user_ids = {membership.user_id for membership in memberships}
    users = session.scalars(select(User).where(User.id.in_(user_ids))).all()
    by_id = {user.id: user for user in users}
    return [{
        "membership_id": membership.id,
        "id": membership.user_id,
        "email": by_id[membership.user_id].email,
        "role": membership.role,
        "branch_id": membership.branch_id,
        "is_active": by_id[membership.user_id].is_active,
    } for membership in memberships]


@router.post("/users", status_code=status.HTTP_201_CREATED, tags=["users"])
def invite_user(
    payload: UserInvite,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    email = payload.email.strip().lower()
    existing = session.scalar(select(User).where(User.email == email))
    if existing is not None:
        membership = session.scalar(select(Membership).where(
            Membership.organization_id == actor["organization_id"],
            Membership.user_id == existing.id,
        ).limit(1))
        if membership is not None:
            raise HTTPException(status_code=409, detail="User already belongs to this organization")
        user = existing
    else:
        from app.auth.passwords import hash_password
        user = User(email=email, password_hash=hash_password(payload.password), is_active=True)
        session.add(user)
        session.flush()

    if payload.branch_id is not None:
        branch = session.scalar(select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == actor["organization_id"], Branch.is_active.is_(True)))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found")

    membership = Membership(
        organization_id=actor["organization_id"],
        branch_id=payload.branch_id,
        user_id=user.id,
        role=payload.role,
    )
    session.add(membership)
    session.commit()
    session.refresh(membership)
    return {"membership_id": membership.id, "id": user.id, "email": user.email, "role": membership.role, "branch_id": membership.branch_id, "is_active": user.is_active}


@router.patch("/users/{membership_id}", tags=["users"])
def update_user_membership(
    membership_id: int,
    payload: UserUpdate,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    membership = session.scalar(select(Membership).where(Membership.id == membership_id, Membership.organization_id == actor["organization_id"]))
    if membership is None:
        raise HTTPException(status_code=404, detail="Membership not found")
    user = session.get(User, membership.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="User not found")
    if payload.role is not None:
        membership.role = payload.role
    if payload.branch_id is not None:
        branch = session.scalar(select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == actor["organization_id"], Branch.is_active.is_(True)))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found")
        membership.branch_id = payload.branch_id
    if payload.is_active is not None:
        user.is_active = payload.is_active
    session.commit()
    session.refresh(membership)
    session.refresh(user)
    return {"membership_id": membership.id, "id": user.id, "email": user.email, "role": membership.role, "branch_id": membership.branch_id, "is_active": user.is_active}


@router.post("/integrations/{connection_id}/activate", tags=["integrations"])
def activate_integration(
    connection_id: int,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    connection = session.scalar(select(MessengerConnection).where(MessengerConnection.id == connection_id, MessengerConnection.organization_id == actor["organization_id"]))
    if connection is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    connection.is_active = True
    connection.last_error = None
    session.commit()
    session.refresh(connection)
    return {"id": connection.id, "provider": connection.provider, "is_active": connection.is_active, "last_error": connection.last_error}


@router.post("/integrations/{connection_id}/deactivate", tags=["integrations"])
def deactivate_integration(
    connection_id: int,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    connection = session.scalar(select(MessengerConnection).where(MessengerConnection.id == connection_id, MessengerConnection.organization_id == actor["organization_id"]))
    if connection is None:
        raise HTTPException(status_code=404, detail="Connection not found")
    connection.is_active = False
    session.commit()
    session.refresh(connection)
    return {"id": connection.id, "provider": connection.provider, "is_active": connection.is_active, "last_error": connection.last_error}


@router.get("/integrations/status", tags=["integrations"])
def integration_status(
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[dict]:
    rows = session.scalars(select(MessengerConnection).where(
        MessengerConnection.organization_id == tenant["organization_id"],
    ).order_by(MessengerConnection.provider)).all()
    return [{
        "id": row.id,
        "provider": row.provider,
        "branch_id": row.branch_id,
        "is_active": row.is_active,
        "webhook_url": row.webhook_url,
        "last_event_at": row.last_event_at,
        "last_error": row.last_error,
    } for row in rows]


@router.get("/organizations", response_model=list[OrganizationResponse], tags=["organizations"])
def organizations(
    user: User = Depends(current_user),
    session: Session = Depends(get_db),
) -> list[OrganizationResponse]:
    rows = session.scalars(
        select(Organization)
        .join(Membership, Membership.organization_id == Organization.id)
        .where(Membership.user_id == user.id, Organization.is_active.is_(True))
        .distinct()
        .order_by(Organization.name)
    ).all()
    return [OrganizationResponse(
        id=row.id,
        name=row.name,
        description=row.description,
        phone=row.phone,
        email=row.email,
        timezone=row.timezone,
        is_active=row.is_active,
    ) for row in rows]


@router.post("/integrations", tags=["integrations"])
def configure_integration(
    payload: dict,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    provider = str(payload.get("provider") or "").upper()
    if provider not in {"TELEGRAM", "MAX"}:
        raise HTTPException(status_code=422, detail="Provider must be TELEGRAM or MAX")
    token = str(payload.get("token") or "")
    webhook_secret = str(payload.get("webhook_secret") or "")
    if not token:
        raise HTTPException(status_code=422, detail="Integration token is required")

    try:
        token_enc = encrypt_secret(token)
        webhook_enc = encrypt_secret(webhook_secret) if webhook_secret else None
    except RuntimeError as exc:
        raise HTTPException(status_code=503, detail="Messenger encryption is not configured") from exc

    branch_id = payload.get("branch_id")
    if branch_id is not None:
        branch = session.scalar(select(Branch).where(Branch.id == int(branch_id), Branch.organization_id == actor["organization_id"]))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found")

    connection = session.scalar(select(MessengerConnection).where(
        MessengerConnection.organization_id == actor["organization_id"],
        MessengerConnection.provider == provider,
    ))
    if connection is None:
        connection = MessengerConnection(
            organization_id=actor["organization_id"],
            branch_id=int(branch_id) if branch_id is not None else None,
            provider=provider,
            token_enc=token_enc,
            webhook_secret_enc=webhook_enc,
            is_active=False,
        )
        session.add(connection)
    else:
        connection.branch_id = int(branch_id) if branch_id is not None else None
        connection.token_enc = token_enc
        connection.webhook_secret_enc = webhook_enc
        connection.last_error = None
    session.commit()
    session.refresh(connection)
    return {
        "id": connection.id,
        "provider": provider,
        "branch_id": connection.branch_id,
        "is_active": connection.is_active,
        "webhook_url": connection.webhook_url,
        "last_event_at": connection.last_event_at,
        "last_error": connection.last_error,
    }


@router.post("/branches", status_code=status.HTTP_201_CREATED, tags=["branches"])
def create_branch(
    payload: dict,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    name = str(payload.get("name") or "").strip()
    timezone_name = str(payload.get("timezone") or "Europe/Moscow").strip()
    address = payload.get("address")
    phone = payload.get("phone")
    if not name:
        raise HTTPException(status_code=422, detail="Branch name is required")
    duplicate = session.scalar(select(Branch.id).where(Branch.organization_id == actor["organization_id"], Branch.name == name).limit(1))
    if duplicate is not None:
        raise HTTPException(status_code=409, detail="Branch name already exists")
    branch = Branch(organization_id=actor["organization_id"], name=name, address=address, phone=phone, timezone=timezone_name, is_active=True)
    session.add(branch)
    session.commit()
    session.refresh(branch)
    return {"id": branch.id, "organization_id": branch.organization_id, "name": branch.name, "address": branch.address, "phone": branch.phone, "timezone": branch.timezone, "is_active": branch.is_active}


@router.get("/branches", tags=["branches"])
def branches(
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[dict]:
    query = select(Branch).where(
        Branch.organization_id == tenant["organization_id"],
        Branch.is_active.is_(True),
    )
    if tenant["branch_id"] is not None:
        query = query.where(Branch.id == tenant["branch_id"])
    rows = session.scalars(query.order_by(Branch.name)).all()
    return [{
        "id": row.id,
        "organization_id": row.organization_id,
        "name": row.name,
        "address": row.address,
        "phone": row.phone,
        "timezone": row.timezone,
        "is_active": row.is_active,
    } for row in rows]


@router.patch("/branches/{branch_id}", tags=["branches"])
def update_branch(
    branch_id: int,
    payload: dict,
    actor: dict = Depends(require_role("OWNER", "ADMIN")),
    session: Session = Depends(get_db),
) -> dict:
    branch = session.scalar(select(Branch).where(Branch.id == branch_id, Branch.organization_id == actor["organization_id"]))
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    allowed = {"name", "address", "phone", "timezone", "is_active"}
    for field, value in payload.items():
        if field in allowed:
            setattr(branch, field, value)
    session.commit()
    session.refresh(branch)
    return {"id": branch.id, "organization_id": branch.organization_id, "name": branch.name, "address": branch.address, "phone": branch.phone, "timezone": branch.timezone, "is_active": branch.is_active}


@router.get("/overview", tags=["overview"])
def overview(
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> dict:
    organization = session.get(Organization, tenant["organization_id"])
    if organization is None:
        raise HTTPException(status_code=404, detail="Organization not found")
    branch_timezone = organization.timezone
    if tenant["branch_id"] is not None:
        branch = session.get(Branch, tenant["branch_id"])
        if branch is not None:
            branch_timezone = branch.timezone
    try:
        zone = ZoneInfo(branch_timezone)
    except (ZoneInfoNotFoundError, TypeError):
        zone = ZoneInfo("UTC")

    now = datetime.now(timezone.utc)
    local_now = now.astimezone(zone)
    day_start = datetime.combine(local_now.date(), time.min, tzinfo=zone).astimezone(timezone.utc)
    day_end = datetime.combine(local_now.date() + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
    base_filter = _booking_scope(tenant)
    counts = session.execute(
        select(Booking.status, func.count(Booking.id))
        .where(*base_filter, Booking.starts_at >= day_start, Booking.starts_at < day_end)
        .group_by(Booking.status)
    ).all()
    today = {item.value: count for item, count in counts}
    upcoming_query = select(Booking).where(
        *base_filter,
        Booking.starts_at >= now,
        Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
    ).order_by(Booking.starts_at).limit(5)
    upcoming = session.scalars(upcoming_query).all()
    integrations_query = select(MessengerConnection).where(
        MessengerConnection.organization_id == tenant["organization_id"],
        MessengerConnection.is_active.is_(True),
    )
    integration_status = [
        {"provider": connection.provider, "is_active": connection.is_active, "last_event_at": connection.last_event_at}
        for connection in session.scalars(integrations_query).all()
    ]
    return {
        "date": local_now.date().isoformat(),
        "timezone": branch_timezone,
        "bookings_today": sum(today.values()),
        "confirmed_today": today.get(BookingStatus.CONFIRMED.value, 0),
        "pending_today": today.get(BookingStatus.PENDING.value, 0),
        "cancelled_today": today.get(BookingStatus.CANCELLED.value, 0),
        "upcoming": [BookingResponse.from_model(row).model_dump(mode="json") for row in upcoming],
        "integrations": integration_status,
    }


@router.get("/services", tags=["services"])
def list_services(
    include_archived: bool = False,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[dict]:
    query = select(Service).where(Service.organization_id == tenant["organization_id"])
    if not include_archived:
        query = query.where(Service.is_active.is_(True))
    rows = session.scalars(query.order_by(Service.name)).all()
    return [{
        "id": row.id,
        "category_id": row.category_id,
        "name": row.name,
        "description": row.description,
        "price_type": row.price_type,
        "price": row.price,
        "duration_min": row.duration_min,
        "buffer_before_min": row.buffer_before_min,
        "buffer_after_min": row.buffer_after_min,
        "is_active": row.is_active,
    } for row in rows]


@router.post("/services", status_code=status.HTTP_201_CREATED, tags=["services"])
def create_service(
    payload: ServiceCreate,
    actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")),
    session: Session = Depends(get_db),
) -> dict:
    service = Service(
        organization_id=actor["organization_id"],
        category_id=payload.category_id,
        name=payload.name,
        description=payload.description,
        price_type=payload.price_type,
        price=payload.price,
        duration_min=payload.duration_min,
        buffer_before_min=payload.buffer_before_min,
        buffer_after_min=payload.buffer_after_min,
        is_active=True,
    )
    session.add(service)
    session.commit()
    session.refresh(service)
    return {
        "id": service.id,
        "category_id": service.category_id,
        "name": service.name,
        "description": service.description,
        "price_type": service.price_type,
        "price": service.price,
        "duration_min": service.duration_min,
        "buffer_before_min": service.buffer_before_min,
        "buffer_after_min": service.buffer_after_min,
        "is_active": service.is_active,
    }


@router.patch("/services/{service_id}", tags=["services"])
def update_service(
    service_id: int,
    payload: ServiceUpdate,
    actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")),
    session: Session = Depends(get_db),
) -> dict:
    service = session.scalar(select(Service).where(
        Service.id == service_id,
        Service.organization_id == actor["organization_id"],
    ))
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(service, field, value)
    session.commit()
    session.refresh(service)
    return {
        "id": service.id,
        "category_id": service.category_id,
        "name": service.name,
        "description": service.description,
        "price_type": service.price_type,
        "price": service.price,
        "duration_min": service.duration_min,
        "buffer_before_min": service.buffer_before_min,
        "buffer_after_min": service.buffer_after_min,
        "is_active": service.is_active,
    }


@router.get("/employees", tags=["employees"])
def list_employees(
    include_archived: bool = False,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[dict]:
    query = select(Employee).where(Employee.organization_id == tenant["organization_id"])
    if tenant["branch_id"] is not None:
        query = query.where(Employee.branch_id == tenant["branch_id"])
    if not include_archived:
        query = query.where(Employee.is_active.is_(True))
    rows = session.scalars(query.order_by(Employee.last_name, Employee.first_name)).all()
    return [{"id": row.id, "branch_id": row.branch_id, "first_name": row.first_name, "last_name": row.last_name, "phone": row.phone, "photo_url": row.photo_url, "is_active": row.is_active} for row in rows]


@router.post("/employees", status_code=status.HTTP_201_CREATED, tags=["employees"])
def create_employee(
    payload: EmployeeCreate,
    actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")),
    session: Session = Depends(get_db),
) -> dict:
    branch = session.scalar(select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == actor["organization_id"], Branch.is_active.is_(True)))
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    employee = Employee(organization_id=actor["organization_id"], branch_id=branch.id, first_name=payload.first_name, last_name=payload.last_name, phone=payload.phone, photo_url=payload.photo_url, is_active=True)
    session.add(employee)
    session.commit()
    session.refresh(employee)
    return {"id": employee.id, "branch_id": employee.branch_id, "first_name": employee.first_name, "last_name": employee.last_name, "phone": employee.phone, "photo_url": employee.photo_url, "is_active": employee.is_active}


@router.patch("/employees/{employee_id}", tags=["employees"])
def update_employee(employee_id: int, payload: EmployeeUpdate, actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")), session: Session = Depends(get_db)) -> dict:
    employee = session.scalar(select(Employee).where(Employee.id == employee_id, Employee.organization_id == actor["organization_id"]))
    if employee is None:
        raise HTTPException(status_code=404, detail="Employee not found")
    changes = payload.model_dump(exclude_unset=True)
    if "branch_id" in changes:
        branch = session.scalar(select(Branch).where(Branch.id == changes["branch_id"], Branch.organization_id == actor["organization_id"]))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found")
    for field, value in changes.items():
        setattr(employee, field, value)
    session.commit()
    session.refresh(employee)
    return {"id": employee.id, "branch_id": employee.branch_id, "first_name": employee.first_name, "last_name": employee.last_name, "phone": employee.phone, "photo_url": employee.photo_url, "is_active": employee.is_active}


@router.get("/resources", tags=["resources"])
def list_resources(include_archived: bool = False, tenant: dict = Depends(tenant_context), session: Session = Depends(get_db)) -> list[dict]:
    query = select(Resource).where(Resource.organization_id == tenant["organization_id"])
    if tenant["branch_id"] is not None:
        query = query.where(Resource.branch_id == tenant["branch_id"])
    if not include_archived:
        query = query.where(Resource.is_active.is_(True))
    rows = session.scalars(query.order_by(Resource.name)).all()
    return [{"id": row.id, "branch_id": row.branch_id, "name": row.name, "type": row.type, "description": row.description, "is_active": row.is_active} for row in rows]


@router.post("/resources", status_code=status.HTTP_201_CREATED, tags=["resources"])
def create_resource(payload: ResourceCreate, actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")), session: Session = Depends(get_db)) -> dict:
    branch = session.scalar(select(Branch).where(Branch.id == payload.branch_id, Branch.organization_id == actor["organization_id"], Branch.is_active.is_(True)))
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    resource = Resource(organization_id=actor["organization_id"], branch_id=branch.id, name=payload.name, type=payload.type, description=payload.description, is_active=True)
    session.add(resource)
    session.commit()
    session.refresh(resource)
    return {"id": resource.id, "branch_id": resource.branch_id, "name": resource.name, "type": resource.type, "description": resource.description, "is_active": resource.is_active}


@router.patch("/resources/{resource_id}", tags=["resources"])
def update_resource(resource_id: int, payload: ResourceUpdate, actor: dict = Depends(require_role("OWNER", "ADMIN", "MANAGER")), session: Session = Depends(get_db)) -> dict:
    resource = session.scalar(select(Resource).where(Resource.id == resource_id, Resource.organization_id == actor["organization_id"]))
    if resource is None:
        raise HTTPException(status_code=404, detail="Resource not found")
    changes = payload.model_dump(exclude_unset=True)
    if "branch_id" in changes:
        branch = session.scalar(select(Branch).where(Branch.id == changes["branch_id"], Branch.organization_id == actor["organization_id"]))
        if branch is None:
            raise HTTPException(status_code=404, detail="Branch not found")
    for field, value in changes.items():
        setattr(resource, field, value)
    session.commit()
    session.refresh(resource)
    return {"id": resource.id, "branch_id": resource.branch_id, "name": resource.name, "type": resource.type, "description": resource.description, "is_active": resource.is_active}


@router.get("/availability", tags=["availability"])
def availability(
    branch_id: int = Query(gt=0),
    service_id: int = Query(gt=0),
    employee_id: int | None = Query(default=None, gt=0),
    resource_id: int | None = Query(default=None, gt=0),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> dict:
    branch = session.scalar(select(Branch).where(Branch.id == branch_id, Branch.organization_id == tenant["organization_id"], Branch.is_active.is_(True)))
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    _check_booking_branch(session, tenant, branch_id)
    service = session.scalar(select(Service).where(Service.id == service_id, Service.organization_id == tenant["organization_id"], Service.is_active.is_(True)))
    if service is None:
        raise HTTPException(status_code=404, detail="Service not found")

    from_dt = date_from or datetime.now(timezone.utc)
    to_dt = date_to or (from_dt + timedelta(days=14))
    if to_dt <= from_dt:
        raise HTTPException(status_code=422, detail="date_to must be after date_from")

    zone = ZoneInfo(branch.timezone) if branch.timezone else ZoneInfo("UTC")
    cursor = from_dt.astimezone(zone).replace(minute=0, second=0, microsecond=0)
    slots: list[str] = []
    while cursor < to_dt.astimezone(zone):
        starts_utc = cursor.astimezone(timezone.utc)
        ends_utc = starts_utc + timedelta(minutes=service.duration_min)
        reserved_start = starts_utc - timedelta(minutes=service.buffer_before_min)
        reserved_end = ends_utc + timedelta(minutes=service.buffer_after_min)

        employee_ok = True
        if employee_id is not None:
            employee = session.scalar(select(Employee).where(Employee.id == employee_id, Employee.organization_id == tenant["organization_id"], Employee.branch_id == branch_id, Employee.is_active.is_(True)))
            if employee is None:
                raise HTTPException(status_code=404, detail="Employee not found")
            employee_ok = employee_covers_interval(session, organization_id=tenant["organization_id"], employee_id=employee.id, branch_timezone=branch.timezone, reserved_starts_at=reserved_start, reserved_ends_at=reserved_end)

        resource_ok = True
        if resource_id is not None:
            resource = session.scalar(select(Resource).where(Resource.id == resource_id, Resource.organization_id == tenant["organization_id"], Resource.branch_id == branch_id, Resource.is_active.is_(True)))
            if resource is None:
                raise HTTPException(status_code=404, detail="Resource not found")
            resource_ok = resource_covers_interval(session, organization_id=tenant["organization_id"], resource_id=resource.id, branch_timezone=branch.timezone, reserved_starts_at=reserved_start, reserved_ends_at=reserved_end)

        if employee_ok and resource_ok:
            conflict = session.scalar(select(Booking.id).where(
                Booking.organization_id == tenant["organization_id"],
                Booking.branch_id == branch_id,
                Booking.status.in_([BookingStatus.PENDING, BookingStatus.CONFIRMED]),
                Booking.reserved_starts_at < reserved_end,
                Booking.reserved_ends_at > reserved_start,
                ((Booking.employee_id == employee_id) if employee_id is not None else True),
                ((Booking.resource_id == resource_id) if resource_id is not None else True),
            ).limit(1))
            if conflict is None:
                slots.append(starts_utc.isoformat())
        cursor += timedelta(minutes=30)

    return {"branch_id": branch_id, "service_id": service_id, "timezone": branch.timezone, "slots": slots}


@router.get("/calendar", tags=["calendar"])
def calendar(
    branch_id: int = Query(gt=0),
    date_from: datetime = Query(...),
    date_to: datetime = Query(...),
    service_id: int | None = Query(default=None, gt=0),
    employee_id: int | None = Query(default=None, gt=0),
    resource_id: int | None = Query(default=None, gt=0),
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> dict:
    branch = session.scalar(select(Branch).where(Branch.id == branch_id, Branch.organization_id == tenant["organization_id"]))
    if branch is None:
        raise HTTPException(status_code=404, detail="Branch not found")
    _check_booking_branch(session, tenant, branch_id)
    if date_to <= date_from:
        raise HTTPException(status_code=422, detail="date_to must be after date_from")

    query = select(Booking).where(
        Booking.organization_id == tenant["organization_id"],
        Booking.branch_id == branch_id,
        Booking.starts_at >= date_from,
        Booking.starts_at < date_to,
    )
    if service_id is not None:
        query = query.where(Booking.service_id == service_id)
    if employee_id is not None:
        query = query.where(Booking.employee_id == employee_id)
    if resource_id is not None:
        query = query.where(Booking.resource_id == resource_id)
    rows = session.scalars(query.order_by(Booking.starts_at)).all()

    slots: list[str] = []
    if service_id is not None:
        availability_result = availability(
            branch_id=branch_id,
            service_id=service_id,
            employee_id=employee_id,
            resource_id=resource_id,
            date_from=date_from,
            date_to=date_to,
            tenant=tenant,
            session=session,
        )
        slots = availability_result["slots"]

    return {
        "timezone": branch.timezone,
        "date_from": date_from.isoformat(),
        "date_to": date_to.isoformat(),
        "bookings": [BookingResponse.from_model(row).model_dump(mode="json") for row in rows],
        "slots": slots,
    }


@router.post("/bookings", response_model=BookingResponse, status_code=status.HTTP_201_CREATED, tags=["bookings"])
def create_booking_endpoint(
    payload: BookingCreateRequest,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> BookingResponse:
    if tenant["branch_id"] is not None and payload.branch_id != tenant["branch_id"]:
        raise HTTPException(status_code=403, detail="Booking branch is outside the authenticated scope")
    command = CreateBooking(
        branch_id=payload.branch_id,
        service_id=payload.service_id,
        client_id=payload.client_id,
        employee_id=payload.employee_id,
        resource_id=payload.resource_id,
        starts_at=payload.starts_at,
        source=BookingSource.ADMIN,
    )
    try:
        return BookingResponse.from_model(create_booking(session, command, authenticated_tenant=tenant))
    except BookingConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except BookingPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except BookingValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.get("/bookings", response_model=list[BookingResponse], tags=["bookings"])
def list_bookings(
    status_filter: BookingStatus | None = Query(default=None, alias="status"),
    date_from: datetime | None = None,
    date_to: datetime | None = None,
    branch_id: int | None = Query(default=None, gt=0),
    service_id: int | None = Query(default=None, gt=0),
    employee_id: int | None = Query(default=None, gt=0),
    resource_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> list[BookingResponse]:
    query = select(Booking).where(*_booking_scope(tenant))
    if branch_id is not None:
        _check_booking_branch(session, tenant, branch_id)
        query = query.where(Booking.branch_id == branch_id)
    if service_id is not None:
        query = query.where(Booking.service_id == service_id)
    if employee_id is not None:
        query = query.where(Booking.employee_id == employee_id)
    if resource_id is not None:
        query = query.where(Booking.resource_id == resource_id)
    if status_filter is not None:
        query = query.where(Booking.status == status_filter)
    if date_from is not None:
        query = query.where(Booking.starts_at >= date_from)
    if date_to is not None:
        query = query.where(Booking.starts_at < date_to)
    rows = session.scalars(query.order_by(Booking.starts_at).limit(limit).offset(offset)).all()
    return [BookingResponse.from_model(row) for row in rows]


@router.post("/bookings/{booking_id}/reschedule", response_model=BookingResponse, tags=["bookings"])
def reschedule_booking_endpoint(
    booking_id: int,
    payload: BookingRescheduleRequest,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> BookingResponse:
    try:
        booking = reschedule_booking(
            session,
            booking_id=booking_id,
            starts_at=payload.starts_at,
            authenticated_tenant=tenant,
        )
        return BookingResponse.from_model(booking)
    except BookingConflictError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except BookingPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except BookingValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@router.post("/bookings/{booking_id}/cancel", response_model=BookingResponse, tags=["bookings"])
def cancel_booking_endpoint(
    booking_id: int,
    payload: BookingCancelRequest,
    tenant: dict = Depends(tenant_context),
    session: Session = Depends(get_db),
) -> BookingResponse:
    try:
        booking = cancel_booking(
            session,
            booking_id=booking_id,
            reason=payload.reason,
            authenticated_tenant=tenant,
        )
        return BookingResponse.from_model(booking)
    except BookingPermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
