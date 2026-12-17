from pydantic import BaseModel, Field


class BranchCreate(BaseModel):
    organization_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)
    address: str | None = None
    phone: str | None = Field(default=None, max_length=50)
    timezone: str = "Europe/Moscow"


class BranchResponse(BranchCreate):
    id: int
    is_active: bool
