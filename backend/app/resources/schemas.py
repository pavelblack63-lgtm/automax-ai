from pydantic import BaseModel, Field


class ResourceCreate(BaseModel):
    branch_id: int = Field(gt=0)
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(min_length=1, max_length=100)
    description: str | None = None


class ResourceUpdate(BaseModel):
    branch_id: int | None = Field(default=None, gt=0)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    type: str | None = Field(default=None, min_length=1, max_length=100)
    description: str | None = None
    is_active: bool | None = None
