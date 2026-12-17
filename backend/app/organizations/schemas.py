from pydantic import BaseModel, Field


class OrganizationCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    phone: str | None = Field(default=None, max_length=50)
    email: str | None = Field(default=None, max_length=255)
    timezone: str = "Europe/Moscow"


class OrganizationResponse(OrganizationCreate):
    id: int
    is_active: bool
