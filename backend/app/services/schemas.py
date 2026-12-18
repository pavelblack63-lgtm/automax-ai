from pydantic import BaseModel, Field


class ServiceCreate(BaseModel):
    category_id: int | None = Field(default=None, gt=0)
    name: str = Field(min_length=1, max_length=200)
    description: str | None = None
    price_type: str = Field(default="fixed", pattern="^(fixed|from|agreed)$")
    price: int | None = Field(default=None, ge=0)
    duration_min: int = Field(gt=0, le=1440)
    buffer_before_min: int = Field(default=0, ge=0, le=1440)
    buffer_after_min: int = Field(default=0, ge=0, le=1440)


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = None
    price_type: str | None = Field(default=None, pattern="^(fixed|from|agreed)$")
    price: int | None = Field(default=None, ge=0)
    duration_min: int | None = Field(default=None, gt=0, le=1440)
    buffer_before_min: int | None = Field(default=None, ge=0, le=1440)
    buffer_after_min: int | None = Field(default=None, ge=0, le=1440)
    is_active: bool | None = None
