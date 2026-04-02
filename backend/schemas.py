import datetime
from typing import Optional, List, TypeVar, Generic

from pydantic import BaseModel, EmailStr, Field, model_validator

class UserBase(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=3, max_length=100)

class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=64)
    password_confirm: str

    @model_validator(mode='after')
    def passwords_match(self) -> 'UserCreate':
        if self.password != self.password_confirm:
            raise ValueError("Passwords do not match")
        return self

class UserUpdate(BaseModel):
    email: Optional[EmailStr] = None
    full_name: Optional[str] = Field(None, min_length=3, max_length=100)

class UserPasswordUpdate(BaseModel):
    current_password: str
    new_password: str = Field(min_length=8, max_length=64)
    new_password_confirm: str

    @model_validator(mode='after')
    def passwords_match(self) -> 'UserPasswordUpdate':
        if self.new_password != self.new_password_confirm:
            raise ValueError("New passwords do not match")
        return self

class UserInDB(UserBase):
    id: int
    role: str
    is_active: bool
    created_at: datetime.datetime
    updated_at: datetime.datetime

    class Config:
        from_attributes = True

class UserPublic(UserBase):
    id: int
    role: str
    created_at: datetime.datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in: int # seconds until access token expires

class TokenData(BaseModel):
    email: Optional[str] = None
    user_id: Optional[int] = None
    role: Optional[str] = None

class LoginRequest(BaseModel):
    email: EmailStr
    password: str

class ItemBase(BaseModel):
    title: str = Field(min_length=3, max_length=100)
    description: Optional[str] = Field(None, max_length=1000)
    status: str = Field("pending", pattern="^(pending|completed|in_progress)$", description="Status can be 'pending', 'completed', or 'in_progress'")

class ItemCreate(ItemBase):
    pass

class ItemUpdate(ItemBase):
    title: Optional[str] = Field(None, min_length=3, max_length=100)
    status: Optional[str] = Field(None, pattern="^(pending|completed|in_progress)$", description="Status can be 'pending', 'completed', or 'in_progress'")

class ItemInDB(ItemBase):
    id: int
    owner_id: int
    created_at: datetime.datetime
    updated_at: datetime.datetime

    class Config:
        from_attributes = True

class ItemPublic(ItemInDB):
    owner: UserPublic # Include owner's public info

    class Config:
        from_attributes = True

T = TypeVar('T')

class PaginatedResponse(BaseModel, Generic[T]):
    items: List[T]
    total: int
    page: int
    size: int
    pages: int

class MessageResponse(BaseModel):
    message: str

class ErrorResponse(BaseModel):
    detail: str

class HealthCheckResponse(BaseModel):
    status: str
    message: str