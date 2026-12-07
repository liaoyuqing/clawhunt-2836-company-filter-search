"""ORM 模型：crm_companies / crm_memberships。

业务表统一含 id / org_id / site_id / created_at / created_by / updated_at / deleted_at。
姓名、简称、信用代码等均为虚构测试数据；本模块不含任何真实企业信息。
"""
from __future__ import annotations

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Uuid, func
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    pass


class AuditMixin:
    """统一审计列。"""

    org_id: Mapped[uuid.UUID] = mapped_column(Uuid, nullable=False, index=True)
    site_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Company(Base, AuditMixin):
    __tablename__ = "crm_companies"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    short_name: Mapped[str | None] = mapped_column(String(100), nullable=True)
    uscc: Mapped[str | None] = mapped_column(String(18), nullable=True)
    industry_code: Mapped[str | None] = mapped_column(String(8), nullable=True)
    lifecycle_status: Mapped[str] = mapped_column(String(32), nullable=False)
    health_score: Mapped[int | None] = mapped_column(Integer, nullable=True)
    owner_user_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    staff_size: Mapped[str | None] = mapped_column(String(16), nullable=True)
    merged_into_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, nullable=True)
    lifecycle_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_crm_companies_org_lifecycle", "org_id", "lifecycle_status"),
        Index("ix_crm_companies_org_owner", "org_id", "owner_user_id"),
        Index(
            "ix_crm_companies_org_lifecycle_owner",
            "org_id",
            "lifecycle_status",
            "owner_user_id",
        ),
        Index("ix_crm_companies_org_updated", "org_id", "updated_at"),
        Index("ix_crm_companies_org_uscc", "org_id", "uscc"),
        Index(
            "ix_crm_companies_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        Index(
            "ix_crm_companies_short_name_trgm",
            "short_name",
            postgresql_using="gin",
            postgresql_ops={"short_name": "gin_trgm_ops"},
        ),
    )


class Membership(Base, AuditMixin):
    __tablename__ = "crm_memberships"

    id: Mapped[uuid.UUID] = mapped_column(Uuid, primary_key=True, default=uuid.uuid4)
    company_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("crm_companies.id", ondelete="CASCADE"), nullable=False
    )
    tier: Mapped[str] = mapped_column(String(32), nullable=False)
    status: Mapped[str] = mapped_column(String(16), nullable=False)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    __table_args__ = (Index("ix_crm_memberships_company_status", "company_id", "status"),)
