from pydantic import BaseModel, Field


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=1, max_length=1024)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


class UserInvite(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    role: str = Field(pattern="^(OWNER|ADMIN|MANAGER|VIEWER)$")
    branch_id: int | None = Field(default=None, gt=0)
    password: str = Field(min_length=12, max_length=1024)


class UserUpdate(BaseModel):
    role: str | None = Field(default=None, pattern="^(OWNER|ADMIN|MANAGER|VIEWER)$")
    branch_id: int | None = Field(default=None, gt=0)
    is_active: bool | None = None
