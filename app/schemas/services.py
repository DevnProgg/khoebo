import uuid
from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import Money, ORMModel


class ServiceCreate(BaseModel):
    name: str = Field(min_length=1, max_length=255)
    description: str | None = None
    unit_price: Money = 0


class ServiceUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=255)
    description: str | None = None
    unit_price: Money | None = None
    is_active: bool | None = None


class ServiceOut(ORMModel):
    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    description: str | None
    unit_price: Money
    is_active: bool
    created_at: datetime
    updated_at: datetime
