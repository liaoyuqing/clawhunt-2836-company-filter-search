"""生成并灌入 N 条虚构企业（默认 5 万）与会籍数据。

全部数据由固定随机种子生成，不使用任何真实企业、个人信息或真实信用代码。
连接串只从环境变量 CRM_DATABASE_URL 读取。

用法:
    python scripts/seed.py --rows 50000 --org <uuid> --reset
"""
from __future__ import annotations

import argparse
import os
import random
import sys
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import psycopg  # noqa: E402

DEFAULT_ORG = uuid.UUID("11111111-1111-4111-8111-111111111111")
DEFAULT_USER = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")
SITE_X = uuid.UUID("cccccccc-cccc-4ccc-8ccc-ccccccccccc1")
SITE_Y = uuid.UUID("cccccccc-cccc-4ccc-8ccc-ccccccccccc2")

USCC_CHARS = "0123456789ABCDEFGHJKLMNPQRTUWXY"

NAME_HEAD = [
    "星河", "南屿", "北岸", "澄野", "星轨", "海岚", "青屿", "云栖", "东篱", "西岭",
    "长风", "远山", "清和", "知微", "明远", "启衡", "同川", "素问", "沐野", "拾光",
]
NAME_MID = [
    "智造", "数据", "绿色能源", "供应链", "文旅", "新材料", "医疗器械", "精工", "环保", "物流",
    "信息", "设计", "食品", "纺织", "电子", "建材", "农业", "教育", "健康", "咨询",
]
NAME_TAIL = ["科技有限公司", "股份有限公司", "有限公司", "合伙企业", "集团有限公司"]

LIFECYCLE = ["prospect", "active_coop", "churned", "paused", "archived"]
STAFF = ["xs", "s", "m", "l", "xl"]
TIERS = ["bronze", "silver", "gold", "platinum"]
MEMBERSHIP_STATUS = ["active", "expiring", "expired", "cancelled"]
INDUSTRY = [
    "A01", "B06", "C13", "C26", "C27", "C35", "C39", "D44", "E48", "F51",
    "G54", "H61", "I65", "J66", "K70", "L72", "M74", "N78", "R89", "S91",
]

COMPANY_COLUMNS = (
    "id", "org_id", "site_id", "name", "short_name", "uscc", "industry_code",
    "lifecycle_status", "health_score", "owner_user_id", "staff_size",
    "merged_into_id", "lifecycle_changed_at", "created_at", "created_by",
    "updated_at", "deleted_at",
)
MEMBERSHIP_COLUMNS = (
    "id", "org_id", "site_id", "company_id", "tier", "status",
    "start_at", "end_at", "created_at", "created_by", "updated_at", "deleted_at",
)


def uscc_for(index: int) -> str:
    """确定性生成 18 位、落在 GB 32100 字符集内的虚构代码。"""
    body = "91" + str(310000 + (index % 90000)).zfill(6)
    tail = []
    value = index
    for _ in range(10):
        tail.append(USCC_CHARS[value % len(USCC_CHARS)])
        value //= len(USCC_CHARS)
    return (body + "".join(tail))[:18]


def build_companies(rows: int, org_id: uuid.UUID, owners: list[uuid.UUID], seed: int) -> list[tuple]:
    rng = random.Random(seed)
    base = datetime(2025, 1, 1, tzinfo=timezone.utc)
    out: list[tuple] = []
    for i in range(rows):
        name = rng.choice(NAME_HEAD) + rng.choice(NAME_MID) + rng.choice(NAME_TAIL)
        short = name[:4]
        created = base + timedelta(minutes=i)
        updated = created + timedelta(minutes=rng.randint(0, 50000))
        site = SITE_X if i % 7 else SITE_Y
        # 1% 软删除，0.5% 已合并，用于验证过滤在 5 万量级下依然生效。
        deleted = updated if i % 100 == 0 else None
        merged = uuid.uuid4() if i % 200 == 0 else None
        out.append((
            str(uuid.uuid4()),
            str(org_id),
            str(site),
            name,
            short,
            uscc_for(i),
            rng.choice(INDUSTRY),
            LIFECYCLE[i % len(LIFECYCLE)] if i % 3 else "active_coop",
            rng.randint(0, 100),
            str(owners[i % len(owners)]),
            STAFF[i % len(STAFF)],
            str(merged) if merged else None,
            updated,
            created,
            str(owners[i % len(owners)]),
            updated,
            deleted,
        ))
    return out


def build_memberships(companies: list[tuple], rng: random.Random) -> list[tuple]:
    out: list[tuple] = []
    now = datetime(2026, 6, 1, tzinfo=timezone.utc)
    for index, row in enumerate(companies):
        if index % 5 != 0:  # 20% 企业有会籍
            continue
        status = MEMBERSHIP_STATUS[index % len(MEMBERSHIP_STATUS)]
        out.append((
            str(uuid.uuid4()),
            row[1],
            row[2],
            row[0],
            TIERS[(index // 5) % len(TIERS)],
            status,
            now - timedelta(days=rng.randint(10, 300)),
            now + timedelta(days=rng.randint(-200, 400)),
            now,
            row[9],
            now,
            None,
        ))
    return out


def reseed(rows: int, org_id: uuid.UUID, seed: int, reset: bool) -> dict:
    url = os.environ.get("CRM_DATABASE_URL")
    if not url:
        raise SystemExit("缺少环境变量 CRM_DATABASE_URL")
    dsn = url.replace("postgresql+psycopg://", "postgresql://")
    owners = [DEFAULT_USER, uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa2"),
              uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa3")]
    rng = random.Random(seed + 1)
    companies = build_companies(rows, org_id, owners, seed)
    memberships = build_memberships(companies, rng)

    with psycopg.connect(dsn, autocommit=False) as conn:
        with conn.cursor() as cur:
            if reset:
                cur.execute("TRUNCATE crm_memberships, crm_companies CASCADE")
            with cur.copy(
                "COPY crm_companies (" + ", ".join(COMPANY_COLUMNS) + ") FROM STDIN"
            ) as copy:
                for row in companies:
                    copy.write_row(row)
            with cur.copy(
                "COPY crm_memberships (" + ", ".join(MEMBERSHIP_COLUMNS) + ") FROM STDIN"
            ) as copy:
                for row in memberships:
                    copy.write_row(row)
        conn.commit()
    return {"companies": len(companies), "memberships": len(memberships), "org_id": str(org_id)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="灌入虚构企业与会籍数据")
    parser.add_argument("--rows", type=int, default=50000)
    parser.add_argument("--org", default=str(DEFAULT_ORG))
    parser.add_argument("--seed", type=int, default=20260601)
    parser.add_argument("--reset", action="store_true", help="先清空两张表")
    args = parser.parse_args(argv)

    result = reseed(args.rows, uuid.UUID(args.org), args.seed, args.reset)
    print("seeded companies=%d memberships=%d org=%s" % (
        result["companies"], result["memberships"], result["org_id"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
