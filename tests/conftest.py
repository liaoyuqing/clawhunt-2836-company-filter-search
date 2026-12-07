"""测试夹具：真实 PostgreSQL 16 + pg_trgm。

连接串只从环境变量 CRM_TEST_DATABASE_URL（缺失时回退 CRM_DATABASE_URL）读取。
没有可用数据库时测试直接报错退出，不做静默跳过——本项目不使用 SQLite 替身，
因为 pg_trgm 相似度与 EXISTS 语义必须在目标库上验证。
"""
from __future__ import annotations

import os
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


def _database_url() -> str:
    url = os.environ.get("CRM_TEST_DATABASE_URL") or os.environ.get("CRM_DATABASE_URL")
    if not url:
        raise RuntimeError(
            "缺少 CRM_TEST_DATABASE_URL / CRM_DATABASE_URL；本项目的测试需要 PostgreSQL 16。"
        )
    return url


DATABASE_URL = _database_url()
os.environ["CRM_DATABASE_URL"] = DATABASE_URL

from crm_companies.db import get_engine, reset_engine  # noqa: E402
from crm_companies.models import Base, Company, Membership  # noqa: E402

ORG_A = uuid.UUID("11111111-1111-4111-8111-111111111111")
ORG_B = uuid.UUID("22222222-2222-4222-8222-222222222222")
USER_1 = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
USER_2 = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2")
USER_3 = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3")
SITE_X = uuid.UUID("cccccccc-cccc-4ccc-8ccc-ccccccccccc1")
SITE_Y = uuid.UUID("cccccccc-cccc-4ccc-8ccc-ccccccccccc2")

NOW = datetime(2026, 6, 1, 9, 0, tzinfo=timezone.utc)


def _company(
    cid: str,
    name: str,
    *,
    short_name: str | None = None,
    uscc: str | None = None,
    industry_code: str | None = None,
    lifecycle_status: str = "active_coop",
    health_score: int | None = 60,
    owner_user_id: uuid.UUID | None = USER_1,
    staff_size: str | None = "s",
    org_id: uuid.UUID = ORG_A,
    site_id: uuid.UUID | None = SITE_X,
    updated_at: datetime = NOW,
    created_at: datetime = NOW,
    lifecycle_changed_at: datetime | None = NOW,
    deleted_at: datetime | None = None,
    merged_into_id: uuid.UUID | None = None,
) -> Company:
    return Company(
        id=uuid.UUID(cid),
        org_id=org_id,
        site_id=site_id,
        name=name,
        short_name=short_name,
        uscc=uscc,
        industry_code=industry_code,
        lifecycle_status=lifecycle_status,
        health_score=health_score,
        owner_user_id=owner_user_id,
        staff_size=staff_size,
        merged_into_id=merged_into_id,
        lifecycle_changed_at=lifecycle_changed_at,
        created_at=created_at,
        updated_at=updated_at,
        deleted_at=deleted_at,
    )


def _membership(
    mid: str,
    company_id: uuid.UUID,
    *,
    tier: str,
    status: str,
    start_at: datetime = NOW - timedelta(days=30),
    end_at: datetime | None = NOW + timedelta(days=300),
    org_id: uuid.UUID = ORG_A,
    deleted_at: datetime | None = None,
) -> Membership:
    return Membership(
        id=uuid.UUID(mid),
        org_id=org_id,
        company_id=company_id,
        tier=tier,
        status=status,
        start_at=start_at,
        end_at=end_at,
        deleted_at=deleted_at,
    )


def build_fixtures() -> list[Company]:
    """虚构数据：全部为编造的测试企业，与任何真实主体无关。"""
    c = [
        _company(
            "00000000-0000-4000-8000-000000000001",
            "星河智造科技有限公司",
            short_name="星河智造",
            uscc="91310101MA1FL2XK7B",
            industry_code="C35",
            lifecycle_status="active_coop",
            health_score=88,
            staff_size="m",
            lifecycle_changed_at=NOW - timedelta(days=3),
        ),
        _company(
            "00000000-0000-4000-8000-000000000002",
            "星河数据服务有限公司",
            short_name="星河数据",
            uscc="91310101MA1FL2XK8C",
            industry_code="I65",
            lifecycle_status="active_coop",
            health_score=72,
            owner_user_id=USER_2,
            staff_size="s",
            lifecycle_changed_at=NOW - timedelta(days=2),
        ),
        _company(
            "00000000-0000-4000-8000-000000000003",
            "南屿绿色能源股份有限公司",
            short_name="南屿能源",
            uscc="91310101MA1FL2XK9D",
            industry_code="D44",
            lifecycle_status="churned",
            health_score=35,
            owner_user_id=USER_2,
            staff_size="l",
            site_id=SITE_Y,
        ),
        _company(
            "00000000-0000-4000-8000-000000000004",
            "北岸供应链管理有限公司",
            short_name="北岸供应链",
            uscc="91310101MA1FL2XK0E",
            industry_code="C13",
            lifecycle_status="prospect",
            health_score=51,
            owner_user_id=USER_3,
            staff_size="m",
            site_id=None,
        ),
        _company(
            "00000000-0000-4000-8000-000000000005",
            "已删除样例企业有限公司",
            short_name="已删除样例",
            uscc="91310101MA1FL2XK1F",
            industry_code="C35",
            lifecycle_status="active_coop",
            health_score=90,
            deleted_at=NOW,
        ),
        _company(
            "00000000-0000-4000-8000-000000000006",
            "已合并样例企业有限公司",
            short_name="已合并样例",
            uscc="91310101MA1FL2XK2G",
            industry_code="C35",
            lifecycle_status="active_coop",
            health_score=80,
            merged_into_id=uuid.UUID("00000000-0000-4000-8000-000000000001"),
        ),
        _company(
            "00000000-0000-4000-8000-000000000007",
            "异组织企业有限公司",
            short_name="异组织企业",
            uscc="91310101MA1FL2XK3H",
            industry_code="C35",
            lifecycle_status="active_coop",
            health_score=66,
            org_id=ORG_B,
        ),
        _company(
            "00000000-0000-4000-8000-000000000008",
            "澄野文旅发展有限公司",
            short_name="澄野文旅",
            uscc="91310101MA1FL2XK4J",
            industry_code="R89",
            lifecycle_status="active_coop",
            health_score=64,
            staff_size="l",
            updated_at=NOW - timedelta(days=3),
            created_at=NOW - timedelta(days=10),
        ),
        _company(
            "00000000-0000-4000-8000-000000000009",
            "星轨新材料有限公司",
            short_name="星轨新材",
            uscc="91310101MA1FL2XK5K",
            industry_code="C26",
            lifecycle_status="active_coop",
            health_score=77,
            staff_size="m",
            updated_at=NOW - timedelta(days=1),
        ),
        _company(
            "00000000-0000-4000-8000-00000000000a",
            "海岚医疗器械有限公司",
            short_name="海岚医械",
            uscc="91310101MA1FL2XK6L",
            industry_code="C27",
            lifecycle_status="paused",
            health_score=12,
            staff_size="s",
            lifecycle_changed_at=NOW - timedelta(days=5),
        ),
    ]
    return c


def build_memberships() -> list[Membership]:
    return [
        # 1：active 金卡
        _membership(
            "10000000-0000-4000-8000-000000000001",
            uuid.UUID("00000000-0000-4000-8000-000000000001"),
            tier="gold",
            status="active",
        ),
        # 2：expiring 银卡
        _membership(
            "10000000-0000-4000-8000-000000000002",
            uuid.UUID("00000000-0000-4000-8000-000000000002"),
            tier="silver",
            status="expiring",
        ),
        # 3：已过期（不算在册）
        _membership(
            "10000000-0000-4000-8000-000000000003",
            uuid.UUID("00000000-0000-4000-8000-000000000003"),
            tier="bronze",
            status="expired",
            start_at=NOW - timedelta(days=400),
            end_at=NOW - timedelta(days=40),
        ),
        # 4：无会籍
        # 8：active 白金
        _membership(
            "10000000-0000-4000-8000-000000000008",
            uuid.UUID("00000000-0000-4000-8000-000000000008"),
            tier="platinum",
            status="active",
        ),
        # 9：active 金卡 + 已删除会籍（不应影响档位）
        _membership(
            "10000000-0000-4000-8000-000000000009",
            uuid.UUID("00000000-0000-4000-8000-000000000009"),
            tier="gold",
            status="active",
        ),
        _membership(
            "10000000-0000-4000-8000-00000000000a",
            uuid.UUID("00000000-0000-4000-8000-000000000009"),
            tier="legacy",
            status="active",
            deleted_at=NOW,
        ),
    ]


@pytest.fixture(scope="session", autouse=True)
def _database() -> None:
    reset_engine()
    engine = get_engine()
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
        conn.execute(text("DROP TABLE IF EXISTS crm_memberships CASCADE"))
        conn.execute(text("DROP TABLE IF EXISTS crm_companies CASCADE"))
    Base.metadata.create_all(engine)
    yield
    reset_engine()


@pytest.fixture()
def client() -> TestClient:
    from crm_companies.main import app

    reset_engine()
    engine = get_engine()
    Base.metadata.drop_all(engine)
    with engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS pg_trgm"))
    Base.metadata.create_all(engine)

    from crm_companies.db import get_session_factory

    session = get_session_factory()()
    try:
        session.add_all(build_fixtures())
        session.add_all(build_memberships())
        session.commit()
    finally:
        session.close()

    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def headers() -> dict[str, str]:
    return {"X-User-Id": str(USER_1), "X-Org-Id": str(ORG_A)}


def get(client: TestClient, headers: dict[str, str], **params):
    return client.get("/api/crm/companies", params=params, headers=headers)
