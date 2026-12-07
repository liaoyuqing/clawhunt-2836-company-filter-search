"""AC 自检：对接口逐条打点，输出固定字段的机器可读日志。

两种模式：
- 默认进程内模式：用 FastAPI TestClient 直接调用 ASGI 应用（真实路由、校验、序列化、真实数据库）；
- 联网模式：设置 --base / 环境变量 CRM_BASE_URL 时，用 httpx 打真实 HTTP 服务。

用法:
    python scripts/ac_check.py                      # 进程内
    python scripts/ac_check.py --base <服务根地址>   # 真实 HTTP

每行字段: AC | CHECK | EXPECT | ACTUAL | RESULT | EVIDENCE
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

import httpx  # noqa: E402

DEFAULT_ORG = "11111111-1111-4111-8111-111111111111"
DEFAULT_USER = "aaaaaaaa-aaaa-4aaa-8aaa-aaaaaaaaaaa1"
USCC = "91359984C0M1000000"


def line(ac: str, check: str, expect: str, actual: str, evidence: str) -> bool:
    ok = str(expect) == str(actual)
    print(
        "AC=%s | CHECK=%s | EXPECT=%s | ACTUAL=%s | RESULT=%s | EVIDENCE=%s"
        % (ac, check, expect, actual, "PASS" if ok else "FAIL", evidence)
    )
    return ok


def make_client(base: str | None, headers: dict[str, str]) -> httpx.Client:
    if base:
        return httpx.Client(base_url=base, headers=headers, timeout=30.0)
    from fastapi.testclient import TestClient

    from crm_companies.main import app

    return TestClient(app, headers=headers)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--base",
        default=os.environ.get("CRM_BASE_URL"),
        help="服务根地址；为空时用进程内 TestClient 调用 ASGI 应用",
    )
    parser.add_argument("--org", default=DEFAULT_ORG)
    parser.add_argument("--user", default=DEFAULT_USER)
    parser.add_argument("--uscc", default=USCC)
    args = parser.parse_args(argv)

    headers = {"X-User-Id": args.user, "X-Org-Id": args.org}
    ok = True
    with make_client(args.base, headers) as client:
        r = client.get("/api/crm/companies", params={"page": 1, "page_size": 20})
        body = r.json()
        ok &= line("0", "http_status", 200, r.status_code, "openapi.yaml")
        ok &= line("0", "envelope_keys", "items,page,page_size,total",
                   ",".join(sorted(body)), "tests/test_pagination.py")
        ok &= line("0", "default_page", 1, body["page"], "tests/test_pagination.py")
        ok &= line("0", "default_page_size", 20, body["page_size"], "tests/test_pagination.py")

        r = client.get("/api/crm/companies", params={"q": args.uscc})
        b = r.json()
        ok &= line("3", "uscc_exact_total", 1, b["total"], "tests/test_search.py")
        ok &= line("3", "uscc_exact_uscc", args.uscc, b["items"][0]["uscc"], "tests/test_search.py")

        r = client.get("/api/crm/companies", params={"sort": "created_at"})
        ok &= line("4", "sort_not_in_whitelist_status", 422, r.status_code, "tests/test_sort.py")
        r = client.get("/api/crm/companies", params={"sort": "-health_score"})
        ok &= line("4", "sort_whitelisted_status", 200, r.status_code, "tests/test_sort.py")

        r = client.get(
            "/api/crm/companies",
            params={"q": "星河", "lifecycle_status": "active_coop",
                    "owner_user_id": "me", "page_size": 20},
        )
        b = r.json()
        ok &= line("2", "combo_status", 200, r.status_code, "artifacts/bench/bench.json")
        ok &= line("2", "combo_has_rows", "true",
                   "true" if b["total"] > 0 else "false", "artifacts/bench/bench.json")

        r = client.get("/api/crm/companies",
                       params={"has_active_membership": "true", "page_size": 100})
        b = r.json()
        tiers = [i["current_membership_tier"] for i in b["items"]]
        ok &= line("1", "membership_filter_nonnull_tiers", "true",
                   "true" if bool(tiers) and all(t is not None for t in tiers) else "false",
                   "tests/test_filters_single.py")

        r = client.get("/api/crm/companies", params={"q": "星"})
        ok &= line("1", "q_too_short_status", 422, r.status_code, "tests/test_search.py")

        r = client.get("/api/crm/companies", params={"page_size": 101})
        ok &= line("1", "page_size_over_max_status", 422, r.status_code,
                   "tests/test_pagination.py")

    print("RESULT: " + ("PASS" if ok else "FAIL"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
