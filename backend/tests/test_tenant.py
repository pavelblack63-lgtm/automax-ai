import pytest

from app.tenants.context import get_tenant, reset_tenant, set_tenant


def test_tenant_context_must_be_initialized():
    with pytest.raises(RuntimeError):
        get_tenant()


def test_tenant_context_reset():
    token = set_tenant(organization_id=42, user_id=7)
    assert get_tenant() == {"organization_id": 42, "user_id": 7}
    reset_tenant(token)
    with pytest.raises(RuntimeError):
        get_tenant()
