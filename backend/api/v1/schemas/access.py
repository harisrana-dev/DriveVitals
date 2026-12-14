from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.api.v1.schemas.auth import SignupRequest

CompanyRole = Literal["admin", "sub_admin", "operator", "viewer", "truck"]
CompanyName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]


class AccountCreate(SignupRequest):
    model_config = ConfigDict(extra="forbid")

    role: CompanyRole
    vehicle_id: str | None = Field(default=None, max_length=36)


class CompanyCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: CompanyName
    admin: SignupRequest


class AccountStatusUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    is_active: bool


class AccountRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    user_id: str
    email: str
    full_name: str
    role: str
    company_id: str
    vehicle_id: str | None
    is_active: bool
    created_at: datetime


class CompanyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    company_id: str
    name: str
    created_at: datetime


class CompanySummary(CompanyRead):
    account_count: int
    active_count: int


class ActivityRead(BaseModel):
    event_id: str
    company_name: str
    actor_name: str
    account_name: str
    action: str
    created_at: datetime


class PlatformOverview(BaseModel):
    company_count: int
    account_count: int
    active_count: int
    platform_admin_count: int
    roles: dict[str, int]
    companies: list[CompanySummary]
    activity: list[ActivityRead]
