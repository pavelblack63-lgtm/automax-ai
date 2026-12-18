from pydantic import BaseModel, Field


class EmployeeCreate(BaseModel):
    branch_id: int = Field(gt=0)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    photo_url: str | None = Field(default=None, max_length=500)


class EmployeeUpdate(BaseModel):
    branch_id: int | None = Field(default=None, gt=0)
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    phone: str | None = Field(default=None, max_length=50)
    photo_url: str | None = Field(default=None, max_length=500)
    is_active: bool | None = None
