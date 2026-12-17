"""Server-authoritative tenant context helpers."""
from contextvars import ContextVar

TenantContext = ContextVar[dict | None]

_current_tenant: TenantContext = ContextVar("current_tenant", default=None)


def set_tenant(*, organization_id: int | str, user_id: int | str | None = None) -> object:
    """Set tenant context after authentication and membership validation."""
    token = _current_tenant.set({"organization_id": organization_id, "user_id": user_id})
    return token


def get_tenant() -> dict:
    context = _current_tenant.get()
    if context is None:
        raise RuntimeError("Tenant context is not initialized")
    return context


def reset_tenant(token: object) -> None:
    _current_tenant.reset(token)
