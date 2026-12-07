"""响应模型：列表项与分页信封。"""
from __future__ import annotations

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class CompanyListItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    name: str
    short_name: str | None = None
    uscc: str | None = None
    industry_code: str | None = None
    lifecycle_status: str
    health_score: int | None = None
    owner_user_id: uuid.UUID | None = None
    current_membership_tier: str | None = None
    updated_at: datetime


class CompanyListResponse(BaseModel):
    items: list[CompanyListItem]
    total: int
    page: int
    page_size: int
