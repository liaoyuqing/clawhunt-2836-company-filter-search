"""企业与会籍表、pg_trgm 索引

Revision ID: 0001_companies
Revises:
Create Date: 2026-12-07
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0001_companies"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")

    op.create_table(
        "crm_companies",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("short_name", sa.String(length=100), nullable=True),
        sa.Column("uscc", sa.String(length=18), nullable=True),
        sa.Column("industry_code", sa.String(length=8), nullable=True),
        sa.Column("lifecycle_status", sa.String(length=32), nullable=False),
        sa.Column("health_score", sa.Integer(), nullable=True),
        sa.Column("owner_user_id", sa.Uuid(), nullable=True),
        sa.Column("staff_size", sa.String(length=16), nullable=True),
        sa.Column("merged_into_id", sa.Uuid(), nullable=True),
        sa.Column("lifecycle_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_companies_org_id", "crm_companies", ["org_id"])
    op.create_index("ix_crm_companies_org_lifecycle", "crm_companies", ["org_id", "lifecycle_status"])
    op.create_index("ix_crm_companies_org_owner", "crm_companies", ["org_id", "owner_user_id"])
    op.create_index(
        "ix_crm_companies_org_lifecycle_owner",
        "crm_companies",
        ["org_id", "lifecycle_status", "owner_user_id"],
    )
    op.create_index("ix_crm_companies_org_updated", "crm_companies", ["org_id", "updated_at"])
    op.create_index("ix_crm_companies_org_uscc", "crm_companies", ["org_id", "uscc"])
    op.execute(
        "CREATE INDEX ix_crm_companies_name_trgm ON crm_companies USING gin (name gin_trgm_ops)"
    )
    op.execute(
        "CREATE INDEX ix_crm_companies_short_name_trgm ON crm_companies USING gin (short_name gin_trgm_ops)"
    )

    op.create_table(
        "crm_memberships",
        sa.Column("id", sa.Uuid(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Uuid(),
            sa.ForeignKey("crm_companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("org_id", sa.Uuid(), nullable=False),
        sa.Column("site_id", sa.Uuid(), nullable=True),
        sa.Column("tier", sa.String(length=32), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("start_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("end_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_crm_memberships_company_status", "crm_memberships", ["company_id", "status"])


def downgrade() -> None:
    op.drop_table("crm_memberships")
    op.drop_table("crm_companies")
