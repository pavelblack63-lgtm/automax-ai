from fastapi import APIRouter, Depends, HTTPException

from app.tenants.context import get_tenant

router = APIRouter(prefix="/api/v1")


def tenant_context() -> dict:
    try:
        return get_tenant()
    except RuntimeError as exc:
        raise HTTPException(status_code=401, detail="Tenant context is not initialized") from exc


@router.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "service": "automax-api"}


@router.get("/organizations")
async def organizations(tenant: dict = Depends(tenant_context)):
    return {"items": [], "tenant": tenant["organization_id"]}


@router.get("/branches")
async def branches(tenant: dict = Depends(tenant_context)):
    return {"items": [], "tenant": tenant["organization_id"]}
