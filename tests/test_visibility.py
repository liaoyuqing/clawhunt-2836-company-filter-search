"""组织隔离、软删除、已合并记录与身份校验。"""
from __future__ import annotations

from .conftest import ORG_A, ORG_B, USER_1, get


def test_org_isolation_only_current_org(client, headers):
    body = get(client, headers, page_size=100).json()
    ids = {i["id"] for i in body["items"]}
    assert "00000000-0000-4000-8000-000000000007" not in ids  # 异组织企业


def test_other_org_sees_only_its_own_rows(client, headers):
    other = {"X-User-Id": str(USER_1), "X-Org-Id": str(ORG_B)}
    body = get(client, other, page_size=100).json()
    assert body["total"] == 1
    assert body["items"][0]["short_name"] == "异组织企业"


def test_soft_deleted_excluded(client, headers):
    ids = {i["id"] for i in get(client, headers, page_size=100).json()["items"]}
    assert "00000000-0000-4000-8000-000000000005" not in ids


def test_merged_records_excluded(client, headers):
    ids = {i["id"] for i in get(client, headers, page_size=100).json()["items"]}
    assert "00000000-0000-4000-8000-000000000006" not in ids


def test_soft_deleted_not_found_by_uscc(client, headers):
    body = get(client, headers, q="91310101MA1FL2XK1F").json()
    assert body["total"] == 0


def test_missing_identity_returns_401(client):
    resp = client.get("/api/crm/companies")
    assert resp.status_code == 401
    assert resp.json()["detail"]["code"] == "missing_identity"


def test_invalid_identity_returns_401(client):
    resp = client.get(
        "/api/crm/companies",
        headers={"X-User-Id": "not-a-uuid", "X-Org-Id": str(ORG_A)},
    )
    assert resp.status_code == 401


def test_healthz(client):
    assert client.get("/healthz").json() == {"status": "ok"}
