"""AC2 压测：5 万条虚构企业下的组合查询 p95。

被测查询固定为 q + lifecycle_status + owner_user_id 组合（AC2 指定的形态），
另外给出纯 SQL 与端到端两种口径：
- http：经 FastAPI 路由（含参数校验、序列化），逐步逼近真实调用；
- sql ：同一构造函数生成的 SQL 直接在数据库上执行，用于区分应用侧开销。

用法:
    python scripts/bench.py --iterations 300 --warmup 50 --out artifacts/bench/bench.json
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import sys
import time
import uuid
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

DEFAULT_ORG = uuid.UUID("11111111-1111-4111-8111-111111111111")
DEFAULT_USER = uuid.UUID("aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1")


def percentile(values: list[float], pct: float) -> float:
    if not values:
        return float("nan")
    ordered = sorted(values)
    rank = (len(ordered) - 1) * pct
    low = int(rank)
    high = min(low + 1, len(ordered) - 1)
    return ordered[low] + (ordered[high] - ordered[low]) * (rank - low)


def bench_sql(iterations: int, warmup: int, org_id: uuid.UUID, user_id: uuid.UUID, q: str) -> dict:

    from sqlalchemy.orm import Session

    from crm_companies.db import get_engine
    from crm_companies.filters import (
        CompanyFilters,
        apply_order,
        build_base_query,
        set_trgm_threshold,
    )

    engine = get_engine()
    filters = CompanyFilters(
        org_id=org_id,
        q=q,
        lifecycle_status=("active_coop",),
        owner_user_ids=(user_id,),
        page_size=20,
    )
    timings: list[float] = []
    with Session(engine) as session:
        set_trgm_threshold(session)
        stmt = apply_order(build_base_query(filters), filters).limit(20)
        for _ in range(warmup):
            session.execute(stmt).all()
        for _ in range(iterations):
            start = time.perf_counter()
            rows = session.execute(stmt).all()
            timings.append((time.perf_counter() - start) * 1000.0)
    return {
        "iterations": iterations,
        "warmup": warmup,
        "rows_returned": len(rows),
        "p50_ms": round(percentile(timings, 0.50), 2),
        "p95_ms": round(percentile(timings, 0.95), 2),
        "p99_ms": round(percentile(timings, 0.99), 2),
        "max_ms": round(max(timings), 2),
        "mean_ms": round(statistics.fmean(timings), 2),
    }


def bench_http(iterations: int, warmup: int, org_id: uuid.UUID, user_id: uuid.UUID, q: str) -> dict:
    from fastapi.testclient import TestClient

    from crm_companies.main import app

    headers = {"X-User-Id": str(user_id), "X-Org-Id": str(org_id)}
    params = {
        "q": q,
        "lifecycle_status": "active_coop",
        "owner_user_id": "me",
        "page_size": 20,
    }
    timings: list[float] = []
    with TestClient(app) as client:
        for _ in range(warmup):
            client.get("/api/crm/companies", params=params, headers=headers)
        total = 0
        for _ in range(iterations):
            start = time.perf_counter()
            resp = client.get("/api/crm/companies", params=params, headers=headers)
            timings.append((time.perf_counter() - start) * 1000.0)
            if resp.status_code != 200:
                raise SystemExit("压测请求失败 HTTP %s: %s" % (resp.status_code, resp.text[:400]))
            total = resp.json()["total"]
    return {
        "iterations": iterations,
        "warmup": warmup,
        "total_matched": total,
        "p50_ms": round(percentile(timings, 0.50), 2),
        "p95_ms": round(percentile(timings, 0.95), 2),
        "p99_ms": round(percentile(timings, 0.99), 2),
        "max_ms": round(max(timings), 2),
        "mean_ms": round(statistics.fmean(timings), 2),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="组合查询 p95 压测")
    parser.add_argument("--iterations", type=int, default=300)
    parser.add_argument("--warmup", type=int, default=50)
    parser.add_argument("--q", default="星河")
    parser.add_argument("--org", default=str(DEFAULT_ORG))
    parser.add_argument("--user", default=str(DEFAULT_USER))
    parser.add_argument("--out", default="artifacts/bench/bench.json")
    args = parser.parse_args(argv)

    if not os.environ.get("CRM_DATABASE_URL"):
        raise SystemExit("缺少环境变量 CRM_DATABASE_URL")

    result = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "query": {
            "q": args.q,
            "lifecycle_status": "active_coop",
            "owner_user_id": "me",
            "page_size": 20,
        },
        "sql": bench_sql(args.iterations, args.warmup, uuid.UUID(args.org), uuid.UUID(args.user), args.q),
        "http": bench_http(args.iterations, args.warmup, uuid.UUID(args.org), uuid.UUID(args.user), args.q),
        "threshold_ms": 200.0,
    }
    result["verdict"] = "PASS" if max(result["sql"]["p95_ms"], result["http"]["p95_ms"]) < 200.0 else "FAIL"

    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["verdict"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())